"""Virtual EVSE Edge Agent (IEC 61851-1 Mode 3 + MQTT v5 LWT + OCPP 1.6 command consumer)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from shared.config import (
    GRID_CONFIG,
    three_phase_kw,
    topic_evse_command,
    topic_evse_status,
    topic_evse_telemetry,
)
from shared.models import EVSEStatus, EVSETelemetry
from shared.mqtt_config import configure_mqtt_security

logger = logging.getLogger("gridbalance.evse")


class VirtualEVSEAgent:
    """Simulates a single EVSE connector communicating over MQTT v5."""

    def __init__(
        self,
        evse_id: str,
        initial_connected: bool = False,
        initial_soc_pct: float = 40.0,
        priority: int = 1,
    ) -> None:
        self.evse_id = evse_id
        self.host = os.getenv("MQTT_HOST", "127.0.0.1")
        try:
            self.port = int(os.getenv("MQTT_PORT", "1883"))
        except (TypeError, ValueError):
            self.port = 1883

        self.connected_vehicle = initial_connected
        self.soc_pct = initial_soc_pct
        self.target_soc_pct: float = 80.0
        self.departure_minutes: int = 120
        self.priority = priority
        self.phases: int = 3
        self.assigned_phase: str = "L1"
        self.v2g_enabled: bool = False
        self.v2g_discharge_a: float = 0.0
        self.speed_multiplier: float = 1.0
        self.sim_paused: bool = False
        self.allocated_limit_a = GRID_CONFIG.evse_max_current_a
        self.command_mode = "charge"
        self.last_command_ts = time.monotonic()
        self.network_online = True
        self.fault_active = False
        self._running = True

        self._client = self._build_client()

    def _build_client(self) -> mqtt.Client:
        client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=f"sim-{self.evse_id}",
            protocol=mqtt.MQTTv5,
        )
        configure_mqtt_security(client, default_username=self.evse_id)
        # Configure MQTT v5 Last Will and Testament (LWT)
        lwt_payload = json.dumps({"evse_id": self.evse_id, "status": "offline"})
        client.will_set(topic_evse_status(self.evse_id), payload=lwt_payload, qos=1, retain=False)
        client.on_connect = self._on_connect
        client.on_message = self._on_message
        return client

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        if reason_code == 0:
            client.subscribe(
                [
                    (topic_evse_command(self.evse_id), 1),
                    (f"{GRID_CONFIG.site_id}/sim/control", 1),
                ]
            )
            online_payload = json.dumps({"evse_id": self.evse_id, "status": "online"})
            client.publish(topic_evse_status(self.evse_id), online_payload, qos=1)
            logger.info("%s connected to MQTT v5 broker", self.evse_id)

    def _on_message(self, client, userdata, msg: mqtt.MQTTMessage) -> None:
        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            return
        if not isinstance(data, dict):
            return

        try:
            if msg.topic == topic_evse_command(self.evse_id):
                try:
                    self.allocated_limit_a = float(data.get("allocated_limit_a", self.allocated_limit_a))
                except (TypeError, ValueError):
                    pass
                self.command_mode = data.get("mode", "charge") if isinstance(data.get("mode"), str) else "charge"
                self.last_command_ts = time.monotonic()

            elif msg.topic == f"{GRID_CONFIG.site_id}/sim/control":
                action = data.get("type")
                if action == "set_sim_speed":
                    try:
                        self.speed_multiplier = max(0.5, min(10.0, float(data.get("speed_multiplier", 1.0))))
                    except (TypeError, ValueError):
                        pass
                    self.sim_paused = bool(data.get("paused", False))
                    return
                target = data.get("evse_id")
                if target != self.evse_id:
                    return
                if action == "plug":
                    self.connected_vehicle = True
                    if "soc_pct" in data:
                        try:
                            self.soc_pct = float(data["soc_pct"])
                        except (TypeError, ValueError):
                            pass
                    if "priority" in data:
                        try:
                            self.priority = int(data["priority"])
                        except (TypeError, ValueError):
                            pass
                    self.command_mode = "charge"
                    self.last_command_ts = time.monotonic()
                elif action == "unplug":
                    self.connected_vehicle = False
                elif action == "set_soc" and "soc_pct" in data:
                    try:
                        self.soc_pct = float(data["soc_pct"])
                    except (TypeError, ValueError):
                        pass
                elif action == "set_schedule":
                    if "target_soc_pct" in data:
                        try:
                            self.target_soc_pct = max(10.0, min(100.0, float(data["target_soc_pct"])))
                        except (TypeError, ValueError):
                            pass
                    if "departure_minutes" in data:
                        try:
                            self.departure_minutes = max(5, min(1440, int(data["departure_minutes"])))
                        except (TypeError, ValueError):
                            pass
                elif action == "set_phase":
                    if "phases" in data:
                        try:
                            self.phases = 1 if int(data["phases"]) == 1 else 3
                        except (TypeError, ValueError):
                            pass
                    if "assigned_phase" in data and data["assigned_phase"] in ("L1", "L2", "L3"):
                        self.assigned_phase = data["assigned_phase"]
                elif action == "set_v2g":
                    self.v2g_enabled = bool(data.get("v2g_enabled", False))
                    try:
                        self.v2g_discharge_a = max(0.0, min(16.0, float(data.get("v2g_discharge_a", 10.0 if self.v2g_enabled else 0.0))))
                    except (TypeError, ValueError):
                        self.v2g_discharge_a = 0.0
                elif action == "set_priority" and "priority" in data:
                    try:
                        self.priority = max(1, min(5, int(data["priority"])))
                    except (TypeError, ValueError):
                        pass
                elif action == "fault":
                    self.fault_active = True
                elif action == "clear_fault":
                    self.fault_active = False
                    self.last_command_ts = time.monotonic()
                elif action == "disconnect":
                    self._simulate_abrupt_drop()
                elif action == "reconnect":
                    self._simulate_reconnect()
        except Exception:
            return

    def _simulate_abrupt_drop(self) -> None:
        """Abruptly drop the TCP socket so Mosquitto triggers LWT without clean DISCONNECT."""
        if not self.network_online:
            return
        self.network_online = False
        # Safe 6 A local fallback when offline (Section 4.2)
        self.allocated_limit_a = GRID_CONFIG.evse_min_current_a
        try:
            sock = self._client.socket()
            if sock is not None:
                sock.close()
        except Exception:
            pass
        logger.warning("%s simulated abrupt network drop (LWT triggered, local 6A fallback)", self.evse_id)

    def _simulate_reconnect(self) -> None:
        if self.network_online:
            return
        self.network_online = True
        self.last_command_ts = time.monotonic()
        try:
            self._client.reconnect()
        except Exception:
            pass
        logger.info("%s reconnected to MQTT broker", self.evse_id)

    def _step_physics(self, dt_s: float) -> EVSETelemetry:
        # Check 6s backend heartbeat timeout -> revert to safe 6 A default
        if (time.monotonic() - self.last_command_ts) > GRID_CONFIG.heartbeat_timeout_s:
            effective_limit = min(self.allocated_limit_a, GRID_CONFIG.evse_min_current_a)
        else:
            effective_limit = self.allocated_limit_a

        if self.fault_active:
            status = EVSEStatus.OFFLINE
            current_a = 0.0
        elif not self.connected_vehicle:
            status = EVSEStatus.IDLE
            current_a = 0.0
        elif self.v2g_enabled and self.v2g_discharge_a > 0.0 and self.soc_pct > 25.0:
            status = EVSEStatus.CHARGING
            current_a = 0.0
            if not self.sim_paused:
                v2g_kw = self._compute_power_kw(self.v2g_discharge_a)
                delta_kwh = (v2g_kw * dt_s * self.speed_multiplier) / 3600.0
                self.soc_pct = max(25.0, round(self.soc_pct - (delta_kwh / GRID_CONFIG.default_battery_kwh) * 100.0 * 10.0, 2))
        elif self.soc_pct >= 100.0:
            self.soc_pct = 100.0
            status = EVSEStatus.FULL
            current_a = 0.0
        elif self.command_mode == "pause" or effective_limit < GRID_CONFIG.evse_min_current_a:
            status = EVSEStatus.PAUSED_BY_LB
            current_a = 0.0
        else:
            from shared.config import bms_taper_cap_a

            status = EVSEStatus.CHARGING
            bms_cap = bms_taper_cap_a(self.soc_pct)
            current_a = max(
                GRID_CONFIG.evse_min_current_a,
                min(GRID_CONFIG.evse_max_current_a, effective_limit, bms_cap),
            )
            # Increment SoC based on 1-phase or 3-phase power (scaled for demo visibility)
            power_kw = self._compute_power_kw(current_a)
            if not self.sim_paused:
                delta_kwh = (power_kw * dt_s * self.speed_multiplier) / 3600.0
                self.soc_pct = min(
                    100.0,
                    round(self.soc_pct + (delta_kwh / GRID_CONFIG.default_battery_kwh) * 100.0 * 10.0, 2),
                )

        power_kw = self._compute_power_kw(current_a)
        return EVSETelemetry(
            evse_id=self.evse_id,
            status=status,
            current_a=round(current_a, 1),
            power_kw=power_kw,
            soc_pct=round(self.soc_pct, 1),
            target_soc_pct=round(self.target_soc_pct, 1),
            departure_minutes=self.departure_minutes,
            priority=self.priority,
            phases=self.phases,
            assigned_phase=self.assigned_phase,  # type: ignore[arg-type]
            v2g_enabled=self.v2g_enabled,
            v2g_discharge_a=round(self.v2g_discharge_a, 1) if self.v2g_enabled else 0.0,
            allocated_limit_a=round(effective_limit, 1),
            connected_vehicle=self.connected_vehicle,
        )

    def _compute_power_kw(self, current_a: float) -> float:
        if self.phases == 1:
            return round(((GRID_CONFIG.voltage_v / 1.7320508075688772) * current_a) / 1000.0, 2)
        return three_phase_kw(current_a)

    async def run(self) -> None:
        self._client.connect_async(self.host, self.port, keepalive=4)
        self._client.loop_start()
        try:
            while self._running:
                telem = self._step_physics(GRID_CONFIG.control_loop_interval_s)
                if self.network_online and self._client.is_connected():
                    self._client.publish(
                        topic_evse_telemetry(self.evse_id),
                        telem.model_dump_json(),
                        qos=1,
                    )
                await asyncio.sleep(GRID_CONFIG.control_loop_interval_s)
        finally:
            self._client.loop_stop()
            self._client.disconnect()
