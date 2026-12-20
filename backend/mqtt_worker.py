"""Paho-MQTT v5 worker bridging MQTT broker events into the FastAPI asyncio loop."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Callable, Optional

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from shared.config import (
    GRID_CONFIG,
    TOPIC_ALERTS,
    TOPIC_EVSE_STATUS_WILDCARD,
    TOPIC_EVSE_TELEMETRY_WILDCARD,
    TOPIC_METER_TELEMETRY,
    topic_evse_command,
)
from shared.models import EVSECommand
from shared.mqtt_config import configure_mqtt_security

logger = logging.getLogger("gridbalance.mqtt")


class MQTTWorker:
    """Thread-safe Paho-MQTT v5 client integrated with an asyncio event loop."""

    def __init__(
        self,
        on_meter_telemetry: Callable[[dict], None],
        on_evse_telemetry: Callable[[str, dict], None],
        on_evse_status: Callable[[str, dict], None],
        on_alert: Callable[[dict], None],
    ) -> None:
        self.host = os.getenv("MQTT_HOST", "127.0.0.1")
        try:
            self.port = int(os.getenv("MQTT_PORT", "1883"))
        except (TypeError, ValueError):
            self.port = 1883

        self._on_meter = on_meter_telemetry
        self._on_evse = on_evse_telemetry
        self._on_status = on_evse_status
        self._on_alert = on_alert
        self._loop: Optional[asyncio.AbstractEventLoop] = None

        self.connected = False
        self._client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="backend-core",
            protocol=mqtt.MQTTv5,
        )
        configure_mqtt_security(self._client, default_username="backend-core")

        self._client.on_connect = self._handle_connect
        self._client.on_disconnect = self._handle_disconnect
        self._client.on_message = self._handle_message

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        try:
            self._client.connect_async(self.host, self.port, keepalive=15)
            self._client.loop_start()
        except Exception as exc:
            logger.warning("MQTT initial connect failed (%s); will retry in background.", exc)

    def stop(self) -> None:
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except (OSError, ValueError):
            logger.debug("Ignoring MQTT disconnect error during shutdown.", exc_info=True)

    def _handle_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        if reason_code == 0:
            self.connected = True
            logger.info("Connected to MQTT v5 broker at %s:%s", self.host, self.port)
            client.subscribe(
                [
                    (TOPIC_METER_TELEMETRY, 1),
                    (TOPIC_EVSE_TELEMETRY_WILDCARD, 1),
                    (TOPIC_EVSE_STATUS_WILDCARD, 1),
                    (TOPIC_ALERTS, 1),
                ]
            )
        else:
            self.connected = False
            logger.error("MQTT connection refused: %s", reason_code)

    def _handle_disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None) -> None:
        self.connected = False
        logger.warning("Disconnected from MQTT broker (%s)", reason_code)

    def _handle_message(self, client, userdata, msg: mqtt.MQTTMessage) -> None:
        if self._loop is None:
            return
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Invalid JSON on %s: %s", msg.topic, exc)
            return

        topic = msg.topic
        if topic == TOPIC_METER_TELEMETRY:
            self._loop.call_soon_threadsafe(self._on_meter, payload)
        elif topic.endswith("/telemetry") and "/evse/" in topic:
            parts = topic.split("/")
            evse_id = parts[2] if len(parts) >= 4 else ""
            if not evse_id:
                logger.warning("Ignoring telemetry on malformed topic %s", topic)
                return
            self._loop.call_soon_threadsafe(self._on_evse, evse_id, payload)
        elif topic.endswith("/status") and "/evse/" in topic:
            parts = topic.split("/")
            evse_id = parts[2] if len(parts) >= 4 else ""
            if not evse_id:
                logger.warning("Ignoring status on malformed topic %s", topic)
                return
            self._loop.call_soon_threadsafe(self._on_status, evse_id, payload)
        elif topic == TOPIC_ALERTS:
            self._loop.call_soon_threadsafe(self._on_alert, payload)

    def publish_evse_command(self, command: EVSECommand) -> None:
        if not self.connected:
            return
        topic = topic_evse_command(command.evse_id)
        self._client.publish(topic, command.model_dump_json(), qos=1)

    def publish_sim_control(self, action: dict) -> None:
        if not self.connected:
            return
        self._client.publish(f"{GRID_CONFIG.site_id}/sim/control", json.dumps(action), qos=1)
