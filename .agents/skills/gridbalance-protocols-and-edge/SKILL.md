---
name: gridbalance-protocols-and-edge
description: >-
  Industrial IoT protocol & hardware-in-the-loop (HIL) workflow for GridBalance-IoT:
  MQTT v5 (TLS 1.3, per-device ACLs, <0.5s LWT + 6s edge watchdog), OCPP 1.6J / 2.0.1
  WebSocket adapter, ISO 15118 Plug & Charge, Modbus TCP FC 0x04 smart meter bridge,
  and ESP32 1 kHz IEC 61851-1 PWM firmware. Use when editing MQTT, OCPP, Modbus, or ESP32 code.
---

# GridBalance-IoT Protocols & Field Edge Guide

## 1. MQTT v5 Security & Fail-Safe (`infra/mosquitto/`, `backend/mqtt_worker.py`)

- **Topic Isolation:** Per-device ACLs in `infra/mosquitto/acl.conf` restrict each EVSE to its own telemetry/status topics and read-only command topic; command spoofing across EVSE IDs is blocked at the broker.
- **LWT & Watchdog:** Mosquitto keepalive (`4 s`) triggers Last Will and Testament (`< 0.5 s` release on broker disconnect). Locally, `simulators/evse_agent.py` and `edge_hw/esp32_cp_pwm.ino` fall back to the safe **IEC 61851-1 `6 A` floor** if no backend command arrives within `6 s`.
- **TLS 1.3:** Certificates generated via `infra/mosquitto/gen_certs.sh` (never commit generated `certs/`).

## 2. OCPP 1.6J / 2.0.1 & ISO 15118 (`backend/ocpp_ws.py`, `backend/ocpp_mapper.py`)

- Single WS endpoint `/ocpp/{evse_id}` negotiates both `ocpp1.6` and `ocpp2.0.1` subprotocols.
- **OCPP 1.6J:** `SetChargingProfile`, `RemoteStartTransaction`, `RemoteStopTransaction`, `GetConfiguration`, `Reset`.
- **OCPP 2.0.1:** `BootNotification`, `Heartbeat`, `StatusNotification`, `SecurityEventNotification`, `TransactionEvent`, `GetVariables`, `SetVariables`, `NotifyReport`.
- **ISO 15118 Plug & Charge:** `SignCertificate` (SHA-256 CSR fingerprint), `Get15118EVCertificate`, and `Authorize` (eMAID contract).

## 3. Field Hardware Drivers (`edge_hw/`)

- **Modbus TCP Smart Meter (`edge_hw/modbus_meter.py`):** Polls 3-phase input registers (`L1/L2/L3` Amperes & Volts) over MBAP FC `0x04` and publishes `MeterTelemetry` to MQTT v5.
- **ESP32 1 kHz PWM (`edge_hw/esp32_cp_pwm.ino`, `edge_hw/platformio.ini`):** Maps allocated current `I_alloc` (`6–32 A`) on GPIO 18 via LEDC hardware PWM:
  - `Duty(%) = I_alloc / 0.6` (`6 A -> 10.0%`, `16 A -> 26.7%`, `32 A -> 53.3%`; `< 6 A -> 100.0%` standby).

## 4. Verification Commands

```bash
uv run pytest tests/test_security_acl.py tests/test_edge_modbus.py -v
uv run pytest tests/test_scale_and_integrity.py tests/test_production_readiness.py -v
GRIDBALANCE_DOCKER_E2E=1 uv run pytest tests/test_stress_simulation.py -v
```
