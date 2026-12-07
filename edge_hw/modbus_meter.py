"""Industrial 3-Phase Smart Meter Modbus TCP -> MQTT v5 Bridge (Eastron SDM630 / SunSpec compatible)."""

from __future__ import annotations

import asyncio
import logging
import os
import struct
import sys
from pathlib import Path

import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared.config import GRID_CONFIG, TOPIC_METER_TELEMETRY
from shared.models import MeterTelemetry
from shared.mqtt_config import configure_mqtt_security

logger = logging.getLogger("gridbalance.edge.modbus")


def build_read_input_frame(tx_id: int, unit_id: int, start_reg: int, reg_count: int) -> bytes:
    """Build a Modbus TCP MBAP + FC 0x04 (Read Input Registers) request frame."""
    pdu = struct.pack(">BHH", 0x04, start_reg, reg_count)
    mbap = struct.pack(">HHHB", tx_id & 0xFFFF, 0, len(pdu) + 1, unit_id & 0xFF)
    return mbap + pdu


def parse_meter_floats(payload: bytes) -> tuple[float, float, float, float]:
    """Decode Modbus FC 0x04 response bytes into (L1_A, L2_A, L3_A, V_LL)."""
    if len(payload) < 18 or payload[0] != 0x04:
        raise ValueError(f"Invalid Modbus FC 0x04 payload length/code: {len(payload)}")
    byte_count = payload[1]
    if byte_count < 16 or len(payload) < 2 + byte_count:
        raise ValueError("Truncated Modbus register byte count")
    l1_a, l2_a, l3_a, v_ll = struct.unpack(">ffff", payload[2:18])
    return round(l1_a, 2), round(l2_a, 2), round(l3_a, 2), round(v_ll, 1)


async def read_modbus_meter(
    host: str,
    port: int = 502,
    unit_id: int = 1,
    start_reg: int = 0x0006,
    timeout_s: float = 1.5,
) -> MeterTelemetry:
    """Poll a 3-phase Modbus TCP meter over TCP and return a validated MeterTelemetry model."""
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout_s)
    try:
        writer.write(build_read_input_frame(tx_id=1, unit_id=unit_id, start_reg=start_reg, reg_count=8))
        await writer.drain()
        header = await asyncio.wait_for(reader.readexactly(7), timeout=timeout_s)
        _, proto, length, _ = struct.unpack(">HHHB", header)
        if proto != 0 or length < 2:
            raise ValueError(f"Invalid Modbus TCP MBAP header: proto={proto}, length={length}")
        pdu = await asyncio.wait_for(reader.readexactly(length - 1), timeout=timeout_s)
        l1_a, l2_a, l3_a, v_ll = parse_meter_floats(pdu)
        peak_phase_a = round(max(l1_a, l2_a, l3_a), 2)
        return MeterTelemetry(
            site_id=GRID_CONFIG.site_id,
            feeder_limit_a=GRID_CONFIG.feeder_limit_a,
            base_load_a=peak_phase_a,
            total_load_a=peak_phase_a,
            voltage_v=v_ll,
        )
    finally:
        writer.close()
        await writer.wait_closed()


async def run_modbus_bridge() -> None:
    meter_host = os.getenv("MODBUS_HOST", "127.0.0.1")
    meter_port = int(os.getenv("MODBUS_PORT", "502"))
    unit_id = int(os.getenv("MODBUS_UNIT_ID", "1"))
    mqtt_host = os.getenv("MQTT_HOST", "127.0.0.1")
    mqtt_port = int(os.getenv("MQTT_PORT", "1883"))

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gridbalance-modbus-bridge", protocol=mqtt.MQTTv5)
    configure_mqtt_security(client, default_username="meter-1")
    client.connect(mqtt_host, mqtt_port, keepalive=15)
    client.loop_start()
    logger.info("Modbus TCP bridge polling %s:%s -> MQTT %s:%s", meter_host, meter_port, mqtt_host, mqtt_port)
    try:
        while True:
            try:
                telem = await read_modbus_meter(meter_host, meter_port, unit_id=unit_id)
                client.publish(TOPIC_METER_TELEMETRY, telem.model_dump_json(), qos=1)
            except (OSError, asyncio.TimeoutError, ValueError) as exc:
                logger.warning("Modbus meter poll failed: %s", exc)
            await asyncio.sleep(GRID_CONFIG.control_loop_interval_s)
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    asyncio.run(run_modbus_bridge())
