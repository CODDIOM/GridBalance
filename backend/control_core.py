"""Control Core state machine and 2-second closed-loop orchestration."""

from __future__ import annotations

import logging
import math
import os
import time
import uuid
from dataclasses import replace
from typing import Literal, Optional

from fastapi import WebSocket
from pydantic import ValidationError

from backend.ai_agent import AIOpsAgent
from backend.database import TelemetryDatabase
from backend.forecaster import LoadForecaster
from backend.load_balancer import LoadBalancer, evse_phases
from backend.mqtt_worker import MQTTWorker
from backend.ocpp_mapper import create_evse_command
from backend.session_manager import SessionManager
from backend.sim_actions import apply_sim_action
from backend.telemetry_reporter import build_analytics, build_audit_bundle, build_billing
from backend.telemetry_reporter import format_prometheus_metrics as render_prometheus_metrics
from shared.config import GRID_CONFIG, three_phase_kw
from shared.models import AlertEvent, AllocationMode, EVSEStatus, EVSETelemetry, KPIMetrics, SystemSnapshot, utc_now_iso

logger = logging.getLogger("gridbalance.core")
class ControlCoreState:
    """Holds live EVSE/meter state, runs the 2 s control cycle, and tracks KPIs & sessions."""
    def __init__(self, db_path: str | None = None) -> None:
        resolved_db = db_path if db_path is not None else os.getenv("GRIDBALANCE_DB_PATH", "gridbalance.db")
        self.load_balancer = LoadBalancer(GRID_CONFIG)
        self.active_site_id: str = GRID_CONFIG.site_id
        self.db = TelemetryDatabase(resolved_db)
        self.allocation_mode: AllocationMode = AllocationMode.EQUAL
        self.base_load_a: float = 45.0
        self.solar_generation_a: float = 0.0
        self.bess_discharge_a: float = 0.0
        self.bess_soc_pct: float = 80.0
        self.auto_bess_enabled: bool = False
        self.auto_thermal_enabled: bool = False
        self.agent_cap_a: Optional[float] = None
        self.admin_override: bool = False
        self.ai_agent = AIOpsAgent()
        _stored_mode = self.db.get_agent_setting("mode") if hasattr(self.db, "get_agent_setting") else None
        if _stored_mode:
            try:
                self.ai_agent.set_mode(_stored_mode)
            except ValueError:
                pass
        if hasattr(self.db, "get_agent_setting"):
            if self.db.get_agent_setting("admin_override") == "1":
                self.admin_override = True
            _stored_cap = self.db.get_agent_setting("agent_cap_a")
            if _stored_cap:
                try:
                    self.agent_cap_a = round(max(6.0, min(min(99.0, self.load_balancer.config.feeder_limit_a), float(_stored_cap))), 1)
                except (TypeError, ValueError):
                    pass
        self.ocpp_log: list[dict] = []
        self.voltage_v: float = GRID_CONFIG.voltage_v
        self.transformer_temp_c: float = 45.0
        self.safety_margin_a: float = GRID_CONFIG.safety_margin_a
        self.tariff_rates: dict[str, float] = {"off_peak": 1.85, "standard": 3.20, "peak": 4.90}
        self.spot_price_override_tl: Optional[float] = None
        self.forecaster = LoadForecaster()
        self.created_monotonic: float = time.monotonic()
        self.last_cycle_monotonic: float = 0.0
        self.sim_speed_multiplier: float = 1.0
        self.sim_paused: bool = False
        self.peak_shaved_a: float = 0.0
        self.total_energy_kwh: float = 0.0
        self.estimated_cost_saved_tl: float = 0.0
        self.active_scenario: str = "daytime_peak"
        self.scenario_started_at: Optional[float] = None
        self.stress_stage: int = -1
        self.dataset_samples: list[dict] = []
        self.dataset_index: int = 0
        self.dataset_hour: Optional[str] = None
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
        self._last_cycle_base_a: float = 0.0
        self._paused_alert_signature: str = ""
        self._phase_imbalance_alert_active: bool = False
        self.ws_clients: set[WebSocket] = set()
        self.mqtt: Optional[MQTTWorker] = None
        self.is_leader: bool = True
    def activate_site(self, site_id: str, feeder_limit_a: float, safety_margin_a: float) -> None:
        """Switch active site context and update LoadBalancer safety thresholds."""
        self.active_site_id = site_id
        self.safety_margin_a = safety_margin_a
        self.load_balancer = LoadBalancer(
            replace(
                self.load_balancer.config,
                site_id=site_id,
                feeder_limit_a=feeder_limit_a,
                safety_margin_a=safety_margin_a,
            )
        )
        if self.agent_cap_a is not None:
            self.agent_cap_a = round(max(6.0, min(min(99.0, feeder_limit_a), self.agent_cap_a)), 1)
        self.run_control_cycle()
    def set_safety_margin(self, margin_a: float) -> None:
        """Update the safety margin on both the core and the active load balancer."""
        self.safety_margin_a = round(max(0.5, min(15.0, margin_a)), 2)
        self.load_balancer = LoadBalancer(replace(self.load_balancer.config, safety_margin_a=self.safety_margin_a))
    @property
    def feeder_limit_a(self) -> float:
        """Configured feeder rating for the currently active site (before derating)."""
        return self.load_balancer.config.feeder_limit_a
    def persist_agent_override(self) -> None:
        if hasattr(self.db, "set_agent_setting"):
            self.db.set_agent_setting("admin_override", "1" if self.admin_override else "0")
            self.db.set_agent_setting("agent_cap_a", "" if self.agent_cap_a is None else f"{self.agent_cap_a:.1f}")
    def add_alert(
        self, severity: Literal["info", "warning", "critical"], source: str, message: str, operator: str = "system"
    ) -> None:
        alert = AlertEvent(
            id=str(uuid.uuid4())[:8],
            severity=severity,
            source=source,
            message=message,
            operator=operator,
        )
        self.alerts.insert(0, alert)
        self.alerts = self.alerts[:50]
        self.db.log_alert(alert)
    def on_meter_telemetry(self, payload: dict) -> None:
        if not isinstance(payload, dict):
            logger.warning("Ignoring non-dict meter telemetry: %r", payload)
            return
        try:
            raw_base = float(payload.get("base_load_a", self.base_load_a))
        except (TypeError, ValueError):
            logger.warning("Ignoring malformed meter telemetry: %r", payload)
            return
        if not math.isfinite(raw_base):
            logger.warning("Ignoring non-finite meter telemetry: %r", payload)
            return
        new_base = round(max(0.0, min(200.0, raw_base)), 1)
        if abs(new_base - self.base_load_a) >= 1.0:
            self._last_load_change_ts = time.monotonic()
        self.base_load_a = new_base
        if new_base > self._last_cycle_base_a + 0.5:
            self.run_control_cycle()
    def on_evse_telemetry(self, evse_id: str, payload: dict) -> None:
        if evse_id not in self.evses or not isinstance(payload, dict):
            logger.warning("Ignoring EVSE telemetry from %s: %r", evse_id, payload)
            return
        payload = {**payload, "evse_id": evse_id}
        try:
            telem = EVSETelemetry(**payload)
        except (ValidationError, TypeError, ValueError) as exc:
            logger.warning("Malformed EVSE telemetry from %s: %s", evse_id, exc)
            return
        now = time.monotonic()
        if telem.status == EVSEStatus.OFFLINE:
            self.offline_detected_at.setdefault(evse_id, now)
        elif evse_id in self.offline_detected_at:
            self.kpis.last_offline_recovery_s = round(now - self.offline_detected_at.pop(evse_id), 2)
            self.add_alert("info", evse_id, f"{evse_id} reconnected and re-synced in {self.kpis.last_offline_recovery_s:.2f} s.")
        prev = self.evses.get(evse_id)
        for field in ("manual_cap_a", "profile_cap_a"):
            if prev is not None and getattr(telem, field) is None:
                setattr(telem, field, getattr(prev, field))
        if prev and prev.connected_vehicle != telem.connected_vehicle:
            self._last_load_change_ts = now
        self.evses[evse_id] = telem
        self.last_seen[evse_id] = now
    def on_evse_status(self, evse_id: str, payload: dict) -> None:
        if not isinstance(payload, dict) or evse_id not in self.evses:
            logger.warning("Ignoring EVSE status from %s: %r", evse_id, payload)
            return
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
        elif status is not None and status != "offline" and evse_id in self.evses and evse_id in self.offline_detected_at:
            now = time.monotonic()
            recovery_s = round(now - self.offline_detected_at.pop(evse_id), 2)
            self.kpis.last_offline_recovery_s = recovery_s
            self.last_seen[evse_id] = now
            self.evses[evse_id].status = EVSEStatus.CHARGING if self.evses[evse_id].connected_vehicle else EVSEStatus.IDLE
            self.add_alert("info", evse_id, f"{evse_id} reconnected and re-synced in {recovery_s:.2f} s.")
    def on_alert(self, payload: dict) -> None:
        payload = payload if isinstance(payload, dict) else {}
        sev_raw = str(payload.get("severity") or "info")
        sev: Literal["info", "warning", "critical"] = "critical" if sev_raw == "critical" else ("warning" if sev_raw == "warning" else "info")
        self.add_alert(sev, str(payload.get("source") or "edge")[:64], str(payload.get("message") or "Alert received")[:500])
    def _check_heartbeats(self) -> None:
        now = time.monotonic()
        for evse_id, last_ts in list(self.last_seen.items()):
            evse = self.evses.get(evse_id)
            if evse is None:
                del self.last_seen[evse_id]
                continue
            if evse.status != EVSEStatus.OFFLINE and (now - last_ts) > GRID_CONFIG.heartbeat_timeout_s:
                self.offline_detected_at.setdefault(evse_id, last_ts)
                evse.status = EVSEStatus.OFFLINE
                evse.current_a = 0.0
                evse.power_kw = 0.0
                self.add_alert(
                    "warning",
                    evse_id,
                    f"Heartbeat timeout (> {GRID_CONFIG.heartbeat_timeout_s:.0f} s): {evse_id} marked OFFLINE.",
                )

    def load_default_dataset(self) -> int:
        from backend.scenario_orchestrator import load_default_campus_dataset
        self.dataset_samples = load_default_campus_dataset()
        self.dataset_index = 0
        return len(self.dataset_samples)

    def _advance_stress_test_if_active(self) -> None:
        from backend.scenario_orchestrator import advance_active_scenario
        advance_active_scenario(self)

    def _send_sim_action(self, action: dict) -> None:
        apply_sim_action(self, action)
        if self.mqtt:
            self.mqtt.publish_sim_control(action)

    def _update_session(self, evse: EVSETelemetry, new_limit: float, changed: bool) -> None:
        self.session_manager.db = self.db
        _, tariff_rate = self._tou_tariff()
        self.session_manager.update(evse, new_limit, changed, tariff_rate)

    def _tou_tariff(self) -> tuple[str, float]:
        if self.spot_price_override_tl is not None:
            return "spot", self.spot_price_override_tl
        if self.dataset_hour and ":" in self.dataset_hour:
            try:
                hr = int(self.dataset_hour.split(":")[0])
                tier = "off_peak" if (hr >= 22 or hr < 6) else ("peak" if 17 <= hr < 22 else "standard")
                return tier, self.tariff_rates.get(tier, 3.20)
            except (TypeError, ValueError):
                pass
        if self.base_load_a <= 30.0:
            return "off_peak", self.tariff_rates.get("off_peak", 1.85)
        if self.base_load_a <= 55.0:
            return "standard", self.tariff_rates.get("standard", 3.20)
        return "peak", self.tariff_rates.get("peak", 4.90)

    def get_forecast(self) -> dict:
        eff_limit = self.load_balancer.effective_feeder_limit(self.transformer_temp_c, self.voltage_v)
        v2g_total = sum(e.v2g_discharge_a for e in self.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE)
        return self.forecaster.predict(current_base_a=max(0.0, self.base_load_a - self.solar_generation_a - self.bess_discharge_a - v2g_total), effective_limit_a=eff_limit, safety_margin_a=self.safety_margin_a)

    def get_billing(self) -> dict:
        return build_billing(self)

    def log_ocpp(self, evse_id: str, action: str, payload: dict) -> None:
        self.ocpp_log.insert(0, {"timestamp": utc_now_iso(), "evse_id": evse_id, "action": action, "payload": payload})
        self.ocpp_log = self.ocpp_log[:25]

    def _grid_quality_status(self) -> str:
        if self.voltage_v < 380.0:
            return "sag_derating"
        if self.voltage_v > 415.0:
            return "swell_warning"
        return "nominal"

    def get_analytics(self) -> dict:
        return build_analytics(self)

    def get_audit_bundle(self) -> dict:
        return build_audit_bundle(self)

    def format_prometheus_metrics(self) -> str:
        return render_prometheus_metrics(self)

    def loop_age_s(self) -> Optional[float]:
        """Seconds since the last control cycle (None before the first cycle)."""
        if self.last_cycle_monotonic <= 0.0:
            return None
        return round(time.monotonic() - self.last_cycle_monotonic, 2)

    def uptime_s(self) -> float:
        """Seconds since this control core was created."""
        return round(time.monotonic() - self.created_monotonic, 2)

    def run_control_cycle(self) -> SystemSnapshot:
        cycle_start = time.perf_counter()
        self.last_cycle_monotonic = time.monotonic()
        self._advance_stress_test_if_active()
        self._check_heartbeats()
        self._last_cycle_base_a = self.base_load_a

        evse_list = [self.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
        effective_limit_a = self.load_balancer.effective_feeder_limit(self.transformer_temp_c, self.voltage_v)
        if self.agent_cap_a is not None:
            effective_limit_a = round(min(effective_limit_a, self.agent_cap_a), 1)
        if self.auto_bess_enabled:
            if self.solar_generation_a > self.base_load_a and self.bess_soc_pct < 95.0:
                self.bess_discharge_a = 0.0
                self.bess_soc_pct = round(min(95.0, self.bess_soc_pct + 0.5), 1)
            elif self.base_load_a > 50.0 and self.bess_soc_pct > 15.0:
                self.bess_discharge_a = 15.0
                self.bess_soc_pct = round(max(15.0, self.bess_soc_pct - 0.4), 1)
            else:
                self.bess_discharge_a = 0.0
        v2g_total_a = round(
            sum(
                e.v2g_discharge_a
                for e in evse_list
                if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status != EVSEStatus.OFFLINE
            ),
            2,
        )
        net_base_a = round(max(0.0, self.base_load_a - self.solar_generation_a - self.bess_discharge_a - v2g_total_a), 2)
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
            evse_changed = abs(self._last_allocations.get(evse.evse_id, -1.0) - new_limit) >= 0.1
            if evse_changed:
                changed = True
            self._last_allocations[evse.evse_id] = new_limit

            if evse.status != EVSEStatus.OFFLINE:
                cmd = create_evse_command(evse.evse_id, idx, new_limit, phases=evse.phases)
                self.last_commands[evse.evse_id] = cmd.model_dump()
                if self.mqtt:
                    self.mqtt.publish_evse_command(cmd)
            if evse.evse_id in result.paused_ids:
                evse.status = EVSEStatus.PAUSED_BY_LB

            self._update_session(evse, new_limit, evse_changed)

        if result.paused_ids:
            signature = ",".join(sorted(result.paused_ids))
            if signature != self._paused_alert_signature:
                self._paused_alert_signature = signature
                self.add_alert(
                    "warning",
                    "load-balancer",
                    f"6 A IEC floor active: paused {', '.join(result.paused_ids)} (highest SoC) to protect feeder.",
                )
        else:
            self._paused_alert_signature = ""

        actual_ev_a = round(sum(e.current_a for e in evse_list), 2)
        managed_total_a = round(net_base_a + actual_ev_a, 2)
        if self.auto_thermal_enabled:
            delta_c = 0.4 if managed_total_a > 75.0 else -0.25
            self.transformer_temp_c = round(max(35.0, min(95.0, self.transformer_temp_c + delta_c)), 1)
        allocated_total_a = round(net_base_a + result.managed_ev_load_a, 2)
        unmanaged_total_a = round(net_base_a + result.unmanaged_ev_load_a, 2)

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
        if allocated_total_a > (effective_limit_a - self.safety_margin_a + 0.05):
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
        phase_imbalance_a = round(max(phase_loads_a.values()) - min(phase_loads_a.values()), 1)
        if phase_imbalance_a > 20.0:
            if not self._phase_imbalance_alert_active:
                self._phase_imbalance_alert_active = True
                self.add_alert("warning", "phase-monitor", f"3-phase imbalance {phase_imbalance_a:.1f} A (> 20 A).")
        else:
            self._phase_imbalance_alert_active = False

        agent_insights = self.ai_agent.tick(self)
        snapshot = SystemSnapshot(
            timestamp=utc_now_iso(),
            allocation_mode=self.allocation_mode,
            feeder_limit_a=self.feeder_limit_a,
            effective_feeder_limit_a=effective_limit_a,
            voltage_v=round(self.voltage_v, 1),
            grid_quality_status=self._grid_quality_status(),
            frequency_hz=round(50.0 - max(0.0, (400.0 - self.voltage_v) * 0.005), 2),
            power_factor=0.98,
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
            managed_power_kw=three_phase_kw(managed_total_a, self.voltage_v),
            unmanaged_power_kw=three_phase_kw(unmanaged_total_a, self.voltage_v),
            headroom_a=result.headroom_a,
            phase_loads_a=phase_loads_a,
            phase_imbalance_a=phase_imbalance_a,
            auto_bess_enabled=self.auto_bess_enabled,
            auto_thermal_enabled=self.auto_thermal_enabled,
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
            dataset_hour=self.dataset_hour,
            mqtt_connected=bool(self.mqtt and self.mqtt.connected),
            agent_mode=self.ai_agent.mode,
            agent_cap_a=self.agent_cap_a,
            agent_apply_count=self.ai_agent.apply_count,
            admin_override=self.admin_override,
            agent_insights=agent_insights[:4],
        )
        self.db.log_snapshot(snapshot)
        return snapshot
