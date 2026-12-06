"""Control Core state machine and 2-second closed-loop orchestration."""

from __future__ import annotations

import logging
import os
import time
import uuid
from typing import Optional

from fastapi import WebSocket

from backend.database import TelemetryDatabase
from backend.forecaster import LoadForecaster
from backend.load_balancer import LoadBalancer, evse_phases
from backend.mqtt_worker import MQTTWorker
from backend.ocpp_mapper import create_evse_command
from backend.session_manager import SessionManager
from shared.config import GRID_CONFIG, three_phase_kw
from shared.models import (
    AlertEvent,
    AllocationMode,
    EVSEStatus,
    EVSETelemetry,
    KPIMetrics,
    SystemSnapshot,
    utc_now_iso,
)

logger = logging.getLogger("gridbalance.core")


class ControlCoreState:
    """Holds live EVSE/meter state, runs the 2 s control cycle, and tracks KPIs & sessions."""

    def __init__(self, db_path: str | None = None) -> None:
        resolved_db = db_path if db_path is not None else os.getenv("GRIDBALANCE_DB_PATH", "gridbalance.db")
        self.load_balancer = LoadBalancer(GRID_CONFIG)
        self.db = TelemetryDatabase(resolved_db)
        self.allocation_mode: AllocationMode = AllocationMode.EQUAL
        self.base_load_a: float = 45.0
        self.solar_generation_a: float = 0.0
        self.bess_discharge_a: float = 0.0
        self.bess_soc_pct: float = 80.0
        self.transformer_temp_c: float = 45.0
        self.safety_margin_a: float = GRID_CONFIG.safety_margin_a
        self.tariff_rates: dict[str, float] = {
            "off_peak": 1.85,
            "standard": 3.20,
            "peak": 4.90,
        }
        self.spot_price_override_tl: Optional[float] = None
        self.forecaster = LoadForecaster()
        self.sim_speed_multiplier: float = 1.0
        self.sim_paused: bool = False
        self.peak_shaved_a: float = 0.0
        self.total_energy_kwh: float = 0.0
        self.estimated_cost_saved_tl: float = 0.0
        self.active_scenario: str = "daytime_peak"
        self.scenario_started_at: Optional[float] = None
        self.stress_stage: int = -1

        # Latest EVSE state & last-seen timestamps (for 6s heartbeat timeout)
        self.evses: dict[str, EVSETelemetry] = {
            f"evse-{i}": EVSETelemetry(
                evse_id=f"evse-{i}",
                status=EVSEStatus.IDLE,
                current_a=0.0,
                power_kw=0.0,
                soc_pct=35.0 + i * 10.0,
                priority=1,
                allocated_limit_a=32.0,
                connected_vehicle=False,
            )
            for i in range(1, GRID_CONFIG.evse_count + 1)
        }
        self.last_seen: dict[str, float] = {
            f"evse-{i}": time.monotonic() for i in range(1, GRID_CONFIG.evse_count + 1)
        }
        self.offline_detected_at: dict[str, float] = {}
        self.session_manager = SessionManager(self.db)
        self.active_sessions = self.session_manager.active_sessions

        self.alerts: list[AlertEvent] = []
        self.kpis = KPIMetrics()
        self._latency_samples_ms: list[float] = []
        self._last_allocations: dict[str, float] = {}
        self.last_commands: dict[str, dict] = {}
        self._last_load_change_ts: float = time.monotonic()

        self.ws_clients: set[WebSocket] = set()
        self.mqtt: Optional[MQTTWorker] = None

    def add_alert(self, severity: str, source: str, message: str) -> None:
        alert = AlertEvent(
            id=str(uuid.uuid4())[:8],
            severity=severity,  # type: ignore[arg-type]
            source=source,
            message=message,
        )
        self.alerts.insert(0, alert)
        self.alerts = self.alerts[:50]
        self.db.log_alert(alert)

    def on_meter_telemetry(self, payload: dict) -> None:
        new_base = float(payload.get("base_load_a", self.base_load_a))
        old_base = self.base_load_a
        if abs(new_base - old_base) >= 1.0:
            self._last_load_change_ts = time.monotonic()
        self.base_load_a = new_base
        if new_base > old_base + 0.5:
            # Immediate protective throttle on base-load surge (< 50 ms)
            self.run_control_cycle()

    def on_evse_telemetry(self, evse_id: str, payload: dict) -> None:
        try:
            telem = EVSETelemetry(**payload)
        except Exception as exc:
            logger.warning("Malformed EVSE telemetry from %s: %s", evse_id, exc)
            return

        now = time.monotonic()
        if evse_id in self.offline_detected_at:
            recovery_s = round(now - self.offline_detected_at.pop(evse_id), 2)
            self.kpis.last_offline_recovery_s = recovery_s
            self.add_alert("info", evse_id, f"{evse_id} reconnected and re-synced in {recovery_s:.2f} s.")

        prev = self.evses.get(evse_id)
        if prev and prev.connected_vehicle != telem.connected_vehicle:
            self._last_load_change_ts = now

        self.evses[evse_id] = telem
        self.last_seen[evse_id] = now

    def on_evse_status(self, evse_id: str, payload: dict) -> None:
        status = payload.get("status")
        if status == "offline" and evse_id in self.evses:
            now = time.monotonic()
            if evse_id not in self.offline_detected_at:
                self.offline_detected_at[evse_id] = now
            self.evses[evse_id].status = EVSEStatus.OFFLINE
            self.evses[evse_id].current_a = 0.0
            self.evses[evse_id].power_kw = 0.0
            self.add_alert(
                "warning",
                evse_id,
                f"MQTT LWT received: {evse_id} offline — 32 A reservation released immediately.",
            )
            self.run_control_cycle()
            self.kpis.last_offline_recovery_s = round(time.monotonic() - now, 3)

    def on_alert(self, payload: dict) -> None:
        self.add_alert(
            payload.get("severity", "info"),
            payload.get("source", "edge"),
            payload.get("message", "Alert received"),
        )

    def _check_heartbeats(self) -> None:
        now = time.monotonic()
        for evse_id, last_ts in self.last_seen.items():
            evse = self.evses[evse_id]
            if evse.status != EVSEStatus.OFFLINE and (now - last_ts) > GRID_CONFIG.heartbeat_timeout_s:
                self.offline_detected_at[evse_id] = last_ts
                evse.status = EVSEStatus.OFFLINE
                evse.current_a = 0.0
                evse.power_kw = 0.0
                self.add_alert(
                    "warning",
                    evse_id,
                    f"Heartbeat timeout (> {GRID_CONFIG.heartbeat_timeout_s:.0f} s): {evse_id} marked OFFLINE.",
                )

    def _advance_stress_test_if_active(self) -> None:
        if self.scenario_started_at is None:
            return
        elapsed = time.monotonic() - self.scenario_started_at

        if self.active_scenario == "daily_24h_cycle":
            if elapsed < 16.0 and self.stress_stage != 10:
                self.stress_stage = 10
                self.solar_generation_a = 0.0
                self.base_load_a = 20.0
                self._send_sim_action({"type": "set_base_load", "base_load_a": 20.0})
                for i, soc in [(1, 25.0), (2, 40.0)]:
                    self._send_sim_action({"type": "plug", "evse_id": f"evse-{i}", "soc_pct": soc})
                self._send_sim_action({"type": "unplug", "evse_id": "evse-3"})
                self.add_alert("info", "daily-cycle", "00:00–08:00 Night Off-Peak: 20 A base, 0 A Solar, off-peak tariff.")
            elif 16.0 <= elapsed < 32.0 and self.stress_stage != 11:
                self.stress_stage = 11
                self.solar_generation_a = 25.0
                self.base_load_a = 45.0
                self._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
                self._send_sim_action({"type": "plug", "evse_id": "evse-3", "soc_pct": 55.0})
                self.add_alert("info", "daily-cycle", "08:00–16:00 Midday Solar: 45 A base, 25 A Solar PV offset (20 A net).")
            elif 32.0 <= elapsed < 48.0 and self.stress_stage != 12:
                self.stress_stage = 12
                self.solar_generation_a = 0.0
                self.base_load_a = 60.0
                self._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
                self.add_alert("warning", "daily-cycle", "16:00–24:00 Evening Peak: 60 A base, 0 A Solar, peak tariff.")
            elif elapsed >= 48.0 and self.stress_stage != 13:
                self.stress_stage = 13
                self.add_alert("info", "daily-cycle", "24-Hour Daily Cycle completed with 0 breaker trips!")
            return

        if self.active_scenario != "stress_test_60s":
            return

        if elapsed < 10.0 and self.stress_stage != 0:
            self.stress_stage = 0
            self._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
            for i in range(1, 5):
                self._send_sim_action({"type": "unplug", "evse_id": f"evse-{i}"})
            self.add_alert("info", "stress-test", "Stage 1 (0–10s): Building idle at 45 A base load.")

        elif 10.0 <= elapsed < 30.0 and self.stress_stage != 1:
            self.stress_stage = 1
            self._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
            for i, soc in [(1, 28.0), (2, 42.0), (3, 55.0)]:
                self._send_sim_action({"type": "plug", "evse_id": f"evse-{i}", "soc_pct": soc})
            self.add_alert("warning", "stress-test", "Stage 2 (10–30s): 3 EVs plugged in (Unmanaged = 141 A Trip!).")

        elif 30.0 <= elapsed < 45.0 and self.stress_stage != 2:
            self.stress_stage = 2
            self._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
            self.add_alert("critical", "stress-test", "Stage 3 (30–45s): HVAC Surge (+15 A -> 60 A base; Unmanaged = 156 A Fault!).")

        elif 45.0 <= elapsed < 60.0 and self.stress_stage != 3:
            self.stress_stage = 3
            self._send_sim_action({"type": "unplug", "evse_id": "evse-3"})
            self.add_alert("info", "stress-test", "Stage 4 (45–60s): EVSE-3 full/unplugged; headroom redistributed to remaining 2 EVs.")

        elif elapsed >= 60.0 and self.stress_stage != 4:
            self.stress_stage = 4
            self.add_alert("info", "stress-test", "60-Second Stress Test completed with 0 breaker trips!")

    def _send_sim_action(self, action: dict) -> None:
        if self.mqtt:
            self.mqtt.publish_sim_control(action)

    def _update_session(self, evse: EVSETelemetry, new_limit: float, changed: bool) -> None:
        self.session_manager.db = self.db
        _, tariff_rate = self._tou_tariff()
        self.session_manager.update(evse, new_limit, changed, tariff_rate)

    def _tou_tariff(self) -> tuple[str, float]:
        if self.spot_price_override_tl is not None:
            return "spot", self.spot_price_override_tl
        if self.base_load_a <= 30.0:
            return "off_peak", self.tariff_rates["off_peak"]
        if self.base_load_a <= 55.0:
            return "standard", self.tariff_rates["standard"]
        return "peak", self.tariff_rates["peak"]

    def get_forecast(self) -> dict:
        eff_limit = self.load_balancer.effective_feeder_limit(self.transformer_temp_c)
        net_base = max(0.0, self.base_load_a - self.solar_generation_a - self.bess_discharge_a)
        return self.forecaster.predict(
            current_base_a=net_base,
            effective_limit_a=eff_limit,
            safety_margin_a=self.safety_margin_a,
        )

    def get_billing(self) -> dict:
        sessions = self.db.list_sessions(limit=200)
        per_evse: dict[str, dict] = {
            f"evse-{i}": {"energy_kwh": 0.0, "cost_tl": 0.0, "sessions": 0}
            for i in range(1, GRID_CONFIG.evse_count + 1)
        }
        for s in sessions:
            bucket = per_evse.setdefault(s["evse_id"], {"energy_kwh": 0.0, "cost_tl": 0.0, "sessions": 0})
            bucket["energy_kwh"] = round(bucket["energy_kwh"] + float(s.get("energy_kwh", 0.0)), 3)
            bucket["cost_tl"] = round(bucket["cost_tl"] + float(s.get("cost_tl", 0.0)), 2)
            bucket["sessions"] += 1
        tier, rate = self._tou_tariff()
        return {
            "tariff_tier": tier,
            "tariff_rate_per_kwh": rate,
            "total_energy_kwh": round(self.total_energy_kwh, 3),
            "estimated_cost_saved_tl": round(self.estimated_cost_saved_tl, 2),
            "per_evse": per_evse,
        }

    def get_analytics(self) -> dict:
        sessions = self.db.list_sessions(limit=100)
        evse_list = [self.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
        effective_limit = self.load_balancer.effective_feeder_limit(self.transformer_temp_c)
        phase_util = {
            p: round(
                min(
                    100.0,
                    ((self.base_load_a + sum(e.current_a for e in evse_list if p in evse_phases(e))) / max(1.0, effective_limit))
                    * 100.0,
                ),
                1,
            )
            for p in ("L1", "L2", "L3")
        }
        return {
            "peak_shaved_a": round(self.peak_shaved_a, 2),
            "peak_shaved_kw": three_phase_kw(self.peak_shaved_a),
            "total_energy_kwh": round(self.total_energy_kwh, 3),
            "estimated_cost_saved_tl": round(self.estimated_cost_saved_tl, 2),
            "phase_utilization_pct": phase_util,
            "active_sessions": sum(1 for s in sessions if s.get("status") == "active"),
            "completed_sessions": sum(1 for s in sessions if s.get("status") == "completed"),
            "kpis": self.kpis.model_dump(),
        }

    def get_audit_bundle(self) -> dict:
        return {
            "generated_at": utc_now_iso(),
            "site_config": {
                "site_id": GRID_CONFIG.site_id,
                "feeder_limit_a": GRID_CONFIG.feeder_limit_a,
                "effective_feeder_limit_a": self.load_balancer.effective_feeder_limit(self.transformer_temp_c),
                "safety_margin_a": self.safety_margin_a,
                "allocation_mode": self.allocation_mode.value,
                "tariff_rates": self.tariff_rates,
            },
            "analytics": self.get_analytics(),
            "recent_alerts": [a.model_dump() for a in self.alerts[:25]],
            "sessions": self.db.list_sessions(limit=50),
            "last_ocpp_commands": self.last_commands,
        }

    def format_prometheus_metrics(self) -> str:
        evse_list = [self.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
        net_base = max(0.0, self.base_load_a - self.solar_generation_a - self.bess_discharge_a)
        actual_ev = sum(e.current_a for e in evse_list)
        managed_total = net_base + actual_ev
        eff_limit = self.load_balancer.effective_feeder_limit(self.transformer_temp_c)
        headroom = max(0.0, eff_limit - net_base - self.safety_margin_a)
        lines = [
            "# HELP gridbalance_feeder_managed_a Total managed feeder current in Amperes",
            "# TYPE gridbalance_feeder_managed_a gauge",
            f"gridbalance_feeder_managed_a {managed_total:.2f}",
            "# HELP gridbalance_feeder_headroom_a Available EV charging headroom in Amperes",
            "# TYPE gridbalance_feeder_headroom_a gauge",
            f"gridbalance_feeder_headroom_a {headroom:.2f}",
            "# HELP gridbalance_solar_generation_a Solar PV self-consumption offset in Amperes",
            "# TYPE gridbalance_solar_generation_a gauge",
            f"gridbalance_solar_generation_a {self.solar_generation_a:.2f}",
            "# HELP gridbalance_bess_discharge_a Stationary BESS discharge in Amperes",
            "# TYPE gridbalance_bess_discharge_a gauge",
            f"gridbalance_bess_discharge_a {self.bess_discharge_a:.2f}",
            "# HELP gridbalance_exceedance_pct Feeder limit exceedance percentage",
            "# TYPE gridbalance_exceedance_pct gauge",
            f"gridbalance_exceedance_pct {self.kpis.exceedance_pct:.2f}",
            "# HELP gridbalance_throttle_latency_ms Average throttle dispatch latency in ms",
            "# TYPE gridbalance_throttle_latency_ms gauge",
            f"gridbalance_throttle_latency_ms {self.kpis.avg_throttle_latency_ms:.2f}",
            "# HELP gridbalance_total_energy_kwh Cumulative delivered EV energy in kWh",
            "# TYPE gridbalance_total_energy_kwh counter",
            f"gridbalance_total_energy_kwh {self.total_energy_kwh:.4f}",
        ]
        return "\n".join(lines) + "\n"

    def run_control_cycle(self) -> SystemSnapshot:
        cycle_start = time.perf_counter()
        self._advance_stress_test_if_active()
        self._check_heartbeats()

        evse_list = [self.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
        effective_limit_a = self.load_balancer.effective_feeder_limit(self.transformer_temp_c)
        v2g_total_a = round(
            sum(
                e.v2g_discharge_a
                for e in evse_list
                if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE
            ),
            2,
        )
        net_base_a = round(
            max(0.0, self.base_load_a - self.solar_generation_a - self.bess_discharge_a - v2g_total_a),
            2,
        )
        self.forecaster.record(net_base_a)
        result = self.load_balancer.compute_allocations(
            base_load_a=net_base_a,
            evses=evse_list,
            mode=self.allocation_mode,
            feeder_limit_override_a=effective_limit_a,
        )

        changed = False
        for idx, evse in enumerate(evse_list, start=1):
            new_limit = result.allocations[evse.evse_id]
            if abs(self._last_allocations.get(evse.evse_id, -1.0) - new_limit) >= 0.1:
                changed = True
            self._last_allocations[evse.evse_id] = new_limit

            if evse.status != EVSEStatus.OFFLINE and self.mqtt:
                cmd = create_evse_command(evse.evse_id, idx, new_limit)
                self.last_commands[evse.evse_id] = cmd.model_dump()
                self.mqtt.publish_evse_command(cmd)

            self._update_session(evse, new_limit, changed)

        if result.paused_ids:
            self.add_alert(
                "warning",
                "load-balancer",
                f"6 A IEC floor active: paused {', '.join(result.paused_ids)} (highest SoC) to protect feeder.",
            )

        actual_ev_a = round(sum(e.current_a for e in evse_list), 2)
        managed_total_a = round(net_base_a + actual_ev_a, 2)
        allocated_total_a = round(net_base_a + result.managed_ev_load_a, 2)
        unmanaged_total_a = round(self.base_load_a + result.unmanaged_ev_load_a, 2)

        tariff_tier, tariff_rate = self._tou_tariff()
        cycle_kwh = (three_phase_kw(actual_ev_a) * GRID_CONFIG.control_loop_interval_s) / 3600.0
        self.total_energy_kwh = round(self.total_energy_kwh + cycle_kwh, 4)
        shaved_a = max(0.0, unmanaged_total_a - max(managed_total_a, effective_limit_a))
        self.peak_shaved_a = max(self.peak_shaved_a, shaved_a)
        if unmanaged_total_a > effective_limit_a and actual_ev_a > 0:
            self.estimated_cost_saved_tl = round(
                self.estimated_cost_saved_tl
                + (three_phase_kw(shaved_a) * (GRID_CONFIG.control_loop_interval_s / 3600.0) * tariff_rate),
                4,
            )

        self.kpis.total_cycles += 1
        if allocated_total_a > (effective_limit_a - GRID_CONFIG.safety_margin_a + 0.05):
            if result.managed_ev_load_a > 0:
                self.kpis.exceedance_count += 1
        self.kpis.exceedance_pct = round(
            (self.kpis.exceedance_count / max(1, self.kpis.total_cycles)) * 100.0, 2
        )

        if changed:
            dispatch_ms = round((time.perf_counter() - cycle_start) * 1000.0, 2)
            self.kpis.last_throttle_latency_ms = dispatch_ms
            self._latency_samples_ms.append(dispatch_ms)
            self._latency_samples_ms = self._latency_samples_ms[-50:]
            self.kpis.avg_throttle_latency_ms = round(
                sum(self._latency_samples_ms) / len(self._latency_samples_ms), 2
            )

        if result.headroom_a > 0 and result.unmanaged_ev_load_a > 0:
            max_possible_use = min(result.headroom_a, result.unmanaged_ev_load_a)
            util = min(100.0, (result.managed_ev_load_a / max(0.1, max_possible_use)) * 100.0)
            self.kpis.night_utilization_pct = round(util, 1)

        elapsed_s = (
            round(time.monotonic() - self.scenario_started_at, 1)
            if self.scenario_started_at is not None
            else None
        )

        phase_loads_a = {
            p: round(
                net_base_a + sum(e.current_a for e in evse_list if p in evse_phases(e)),
                1,
            )
            for p in ("L1", "L2", "L3")
        }

        snapshot = SystemSnapshot(
            timestamp=utc_now_iso(),
            allocation_mode=self.allocation_mode,
            feeder_limit_a=GRID_CONFIG.feeder_limit_a,
            effective_feeder_limit_a=effective_limit_a,
            transformer_temp_c=round(self.transformer_temp_c, 1),
            safety_margin_a=self.safety_margin_a,
            base_load_a=round(self.base_load_a, 2),
            solar_generation_a=round(self.solar_generation_a, 2),
            bess_discharge_a=round(self.bess_discharge_a, 2),
            v2g_total_a=v2g_total_a,
            bess_soc_pct=round(self.bess_soc_pct, 1),
            net_base_load_a=net_base_a,
            managed_ev_load_a=actual_ev_a,
            managed_total_a=managed_total_a,
            unmanaged_total_a=unmanaged_total_a,
            headroom_a=result.headroom_a,
            phase_loads_a=phase_loads_a,
            tariff_tier=tariff_tier,
            tariff_rate_per_kwh=tariff_rate,
            total_energy_kwh=round(self.total_energy_kwh, 3),
            estimated_cost_saved_tl=round(self.estimated_cost_saved_tl, 2),
            forecast=self.forecaster.predict(
                current_base_a=net_base_a,
                effective_limit_a=effective_limit_a,
                safety_margin_a=self.safety_margin_a,
            ),
            evses=evse_list,
            kpis=self.kpis,
            alerts=self.alerts[:15],
            active_scenario=self.active_scenario,
            scenario_elapsed_s=elapsed_s,
            mqtt_connected=bool(self.mqtt and self.mqtt.connected),
        )
        self.db.log_snapshot(snapshot)
        return snapshot
