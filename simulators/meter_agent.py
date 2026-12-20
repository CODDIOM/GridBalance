"""Virtual Building Feeder Meter Agent (400 V three-phase)."""

from __future__ import annotations

import asyncio
import json
import logging
import os

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from shared.config import GRID_CONFIG, TOPIC_METER_TELEMETRY
from shared.models import MeterTelemetry
from shared.mqtt_config import configure_mqtt_security

logger = logging.getLogger("gridbalance.meter")


class VirtualFeederMeter:
    """Publishes building base load & feeder limit over MQTT v5 every 2 seconds."""

    def __init__(self, initial_base_load_a: float = 45.0) -> None:
        self.host = os.getenv("MQTT_HOST", "127.0.0.1")
        try:
            self.port = int(os.getenv("MQTT_PORT", "1883"))
        except (TypeError, ValueError):
            self.port = 1883
        self.base_load_a = initial_base_load_a
        self.speed_multiplier: float = 1.0
        self.sim_paused: bool = False
        self._running = True

        self._client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="sim-meter-1",
            protocol=mqtt.MQTTv5,
        )
        configure_mqtt_security(self._client, default_username="meter-1")
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        if reason_code == 0:
            client.subscribe(f"{GRID_CONFIG.site_id}/sim/control", qos=1)
            logger.info("Feeder Meter connected to MQTT v5 broker")

    def _on_message(self, client, userdata, msg: mqtt.MQTTMessage) -> None:
        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            return
        if not isinstance(data, dict):
            return
        try:
            if data.get("type") == "set_base_load" and "base_load_a" in data:
                self.base_load_a = max(0.0, min(GRID_CONFIG.feeder_limit_a, float(data["base_load_a"])))
            elif data.get("type") == "set_sim_speed":
                self.speed_multiplier = max(0.5, min(10.0, float(data.get("speed_multiplier", 1.0))))
                self.sim_paused = bool(data.get("paused", False))
        except (TypeError, ValueError):
            return

    async def run(self) -> None:
        self._client.connect_async(self.host, self.port, keepalive=15)
        self._client.loop_start()
        try:
            while self._running:
                telem = MeterTelemetry(
                    site_id=GRID_CONFIG.site_id,
                    feeder_limit_a=GRID_CONFIG.feeder_limit_a,
                    base_load_a=round(self.base_load_a, 1),
                    total_load_a=round(self.base_load_a, 1),
                    voltage_v=GRID_CONFIG.voltage_v,
                )
                if self._client.is_connected():
                    self._client.publish(TOPIC_METER_TELEMETRY, telem.model_dump_json(), qos=1)
                await asyncio.sleep(GRID_CONFIG.control_loop_interval_s)
        finally:
            self._client.loop_stop()
            self._client.disconnect()
