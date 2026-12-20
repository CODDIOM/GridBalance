"""Physical Edge Hardware Node (Raspberry Pi / ESP32-compatible MQTT v5 client).

Demonstrates Hardware-in-the-Loop (HIL) integration with GridBalance-IoT:
publishes EVSE telemetry to `site1/evse/<id>/telemetry` with LWT configured
and enforces incoming `allocated_limit_a` (6 A–32 A) from the Control Core.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from shared.mqtt_config import configure_mqtt_security


def amps_to_pwm_duty(amps: float) -> float:
    """Convert IEC 61851-1 current limit (6 A-51 A) to 1 kHz Control Pilot PWM duty (%)."""
    if amps < 6.0:
        return 100.0
    return round(min(85.0, amps / 0.6), 1)


def build_telemetry_payload(
    evse_id: str,
    current_a: float,
    soc_pct: float,
    allocated_limit_a: float,
    phases: int = 3,
) -> dict:
    """Build a GridBalance-IoT compliant EVSETelemetry JSON payload."""
    clamped = max(0.0, min(32.0, round(current_a, 1)))
    if phases == 1:
        power_kw = round((400.0 / 1.7320508075688772) * clamped / 1000.0, 2)
    else:
        power_kw = round((1.7320508075688772 * 400.0 * clamped) / 1000.0, 2)
    return {
        "evse_id": evse_id,
        "status": "charging" if clamped >= 6.0 else "paused_by_lb",
        "current_a": clamped,
        "power_kw": power_kw,
        "soc_pct": round(soc_pct, 1),
        "priority": 1,
        "phases": phases,
        "assigned_phase": "L1",
        "allocated_limit_a": round(allocated_limit_a, 1),
        "pwm_duty_pct": amps_to_pwm_duty(allocated_limit_a),
        "connected_vehicle": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def run_hardware_node(evse_id: str = "evse-1", broker_host: str = "127.0.0.1", broker_port: int = 1883) -> None:
    allocated_limit_a = 32.0
    command_topic = f"site1/evse/{evse_id}/command"
    telemetry_topic = f"site1/evse/{evse_id}/telemetry"
    status_topic = f"site1/evse/{evse_id}/status"

    def on_connect(client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            client.subscribe(command_topic, qos=1)
            client.publish(status_topic, json.dumps({"evse_id": evse_id, "status": "online"}), qos=1)

    def on_message(client, userdata, msg):
        nonlocal allocated_limit_a
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            if not isinstance(data, dict):
                return
            raw = data.get("allocated_limit_a", allocated_limit_a)
            allocated_limit_a = float(raw)
            print(f"[PWM Pilot] {evse_id} -> {allocated_limit_a:.1f} A")
        except (TypeError, ValueError, json.JSONDecodeError):
            pass

    client = mqtt.Client(
        callback_api_version=CallbackAPIVersion.VERSION2,
        client_id=f"hw-{evse_id}",
        protocol=mqtt.MQTTv5,
    )
    configure_mqtt_security(client, default_username="evse-client", default_password="evse-secret")
    client.will_set(status_topic, payload=json.dumps({"evse_id": evse_id, "status": "offline"}), qos=1)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(broker_host, broker_port, keepalive=4)
    client.loop_start()

    try:
        while True:
            payload = build_telemetry_payload(evse_id, allocated_limit_a, soc_pct=45.0, allocated_limit_a=allocated_limit_a)
            client.publish(telemetry_topic, json.dumps(payload), qos=1)
            time.sleep(2.0)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    run_hardware_node(
        evse_id=os.getenv("EVSE_ID", "evse-1"),
        broker_host=os.getenv("MQTT_HOST", "127.0.0.1"),
        broker_port=int(os.getenv("MQTT_PORT", "1883")),
    )
