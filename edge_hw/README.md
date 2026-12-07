# Physical Edge Hardware Node (`edge_hw/`)

This directory provides a minimal Hardware-in-the-Loop (HIL) MQTT v5 client for **Raspberry Pi** or **ESP32** devices connecting directly to the GridBalance-IoT Mosquitto broker.

## Quick Run (Raspberry Pi / Linux Edge)
```bash
EVSE_ID=evse-1 MQTT_HOST=127.0.0.1 uv run python edge_hw/esp32_mqtt_node.py
```

- Publishes `EVSETelemetry` every `2 s` to `site1/evse/<evse_id>/telemetry`.
- Configures an MQTT v5 Last Will and Testament (LWT) on `site1/evse/<evse_id>/status`.
- Subscribes to `site1/evse/<evse_id>/command` and applies `allocated_limit_a` (`6 A–32 A`) to the PWM pilot duty cycle.

## Industrial 3-Phase Smart Meter Bridge (Modbus TCP)
`edge_hw/modbus_meter.py` polls Eastron SDM630 / SunSpec 3-phase input registers (`L1/L2/L3 A`, `V`) via Modbus TCP FC `0x04` and publishes `MeterTelemetry` directly to `site1/meter/telemetry`:

```bash
MODBUS_HOST=192.168.1.50 MODBUS_PORT=502 MQTT_HOST=127.0.0.1 uv run python edge_hw/modbus_meter.py
```
