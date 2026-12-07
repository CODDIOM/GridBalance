/*
 * GridBalance-IoT · ESP32 IEC 61851-1 1 kHz Control Pilot PWM + MQTT Firmware
 *
 * Maps incoming Control Core `allocated_limit_a` (6 A..32 A) to an IEC 61851-1
 * Table A.1 1 kHz PWM duty cycle on GPIO 18:
 *   duty(%) = I / 0.6  (6 A -> 10.0%, 16 A -> 26.7%, 32 A -> 53.3%, < 6 A -> 100% pause)
 */
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>

constexpr int CP_PWM_PIN = 18;
constexpr int CP_PWM_FREQ_HZ = 1000;
constexpr int CP_PWM_RES_BITS = 10;  // 0..1023

const char* WIFI_SSID = "GridBalance-Lab";
const char* WIFI_PASS = "REPLACE_WIFI_PASS";
const char* MQTT_HOST = "192.168.1.10";
const int MQTT_PORT = 1883;
const char* EVSE_ID = "evse-1";

WiFiClient espClient;
PubSubClient mqttClient(espClient);
float allocatedLimitA = 32.0f;
unsigned long lastPubMs = 0;

float ampsToDutyPct(float amps) {
  if (amps < 6.0f) return 100.0f;  // IEC 61851-1 steady pilot pause
  float duty = amps / 0.6f;
  return duty > 85.0f ? 85.0f : duty;
}

void applyControlPilotPwm(float amps) {
  float dutyPct = ampsToDutyPct(amps);
  uint32_t maxDuty = (1UL << CP_PWM_RES_BITS) - 1;
  uint32_t raw = static_cast<uint32_t>((dutyPct / 100.0f) * maxDuty);
  ledcWrite(CP_PWM_PIN, raw);
}

void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  StaticJsonDocument<512> doc;
  if (deserializeJson(doc, payload, length) != DeserializationError::Ok) return;
  if (doc.containsKey("allocated_limit_a")) {
    allocatedLimitA = constrain(doc["allocated_limit_a"].as<float>(), 0.0f, 32.0f);
    applyControlPilotPwm(allocatedLimitA);
  }
}

void setup() {
  Serial.begin(115200);
  ledcAttach(CP_PWM_PIN, CP_PWM_FREQ_HZ, CP_PWM_RES_BITS);
  applyControlPilotPwm(allocatedLimitA);

  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(250);

  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  mqttClient.setCallback(onMqttMessage);
  String statusTopic = String("site1/evse/") + EVSE_ID + "/status";
  String lwtPayload = String("{\"evse_id\":\"") + EVSE_ID + "\",\"status\":\"offline\"}";
  if (mqttClient.connect("esp32-cp-1", "evse-client", "evse-secret", statusTopic.c_str(), 1, true, lwtPayload.c_str())) {
    mqttClient.publish(statusTopic.c_str(), (String("{\"evse_id\":\"") + EVSE_ID + "\",\"status\":\"online\"}").c_str(), true);
    mqttClient.subscribe((String("site1/evse/") + EVSE_ID + "/command").c_str(), 1);
  }
}

void loop() {
  mqttClient.loop();
  if (millis() - lastPubMs >= 2000) {
    lastPubMs = millis();
    StaticJsonDocument<384> doc;
    doc["evse_id"] = EVSE_ID;
    doc["status"] = allocatedLimitA >= 6.0f ? "charging" : "paused_by_lb";
    doc["current_a"] = allocatedLimitA;
    doc["power_kw"] = roundf((1.73205f * 400.0f * allocatedLimitA) / 10.0f) / 100.0f;
    doc["soc_pct"] = 45.0f;
    doc["phases"] = 3;
    doc["assigned_phase"] = "L1";
    doc["allocated_limit_a"] = allocatedLimitA;
    doc["pwm_duty_pct"] = ampsToDutyPct(allocatedLimitA);
    doc["connected_vehicle"] = true;
    char out[384];
    serializeJson(doc, out);
    mqttClient.publish((String("site1/evse/") + EVSE_ID + "/telemetry").c_str(), out);
  }
}
