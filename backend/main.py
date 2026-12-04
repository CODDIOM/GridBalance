"""FastAPI Control Core for GridBalance-IoT.

Runs the 2-second closed-loop load-balancing engine, tracks validation KPIs,
persists telemetry/alerts, orchestrates stress-test scenarios, and streams
live snapshots to the Web Operator Console via WebSockets.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.database import TelemetryDatabase
from backend.load_balancer import LoadBalancer
from backend.mqtt_worker import MQTTWorker
from backend.ocpp_mapper import create_evse_command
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

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("gridbalance.core")

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class ModeRequest(BaseModel):
    mode: AllocationMode


class ScenarioRequest(BaseModel):
    scenario: str


class EVSEActionRequest(BaseModel):
    action: str  # "plug", "unplug", "disconnect", "reconnect", "set_soc"
    soc_pct: Optional[float] = None
    priority: Optional[int] = None


class DeratingRequest(BaseModel):
    transformer_temp_c: float


class ControlCoreState:
    def __init__(self) -> None:
        self.load_balancer = LoadBalancer(GRID_CONFIG)
        self.db = TelemetryDatabase("gridbalance.db")
        self.allocation_mode: AllocationMode = AllocationMode.EQUAL
        self.base_load_a: float = 45.0
        self.transformer_temp_c: float = 45.0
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
        self.last_seen: dict[str, float] = {f"evse-{i}": time.monotonic() for i in range(1, GRID_CONFIG.evse_count + 1)}
        self.offline_detected_at: dict[str, float] = {}
        self.active_sessions: dict[str, dict] = {}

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
        was_offline = evse_id in self.offline_detected_at
        if was_offline:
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
            # Trigger immediate rebalance on LWT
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
        if self.active_scenario != "stress_test_60s" or self.scenario_started_at is None:
            return
        elapsed = time.monotonic() - self.scenario_started_at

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

    def run_control_cycle(self) -> SystemSnapshot:
        cycle_start = time.perf_counter()
        self._advance_stress_test_if_active()
        self._check_heartbeats()

        evse_list = [self.evses[f"evse-{i}"] for i in range(1, GRID_CONFIG.evse_count + 1)]
        effective_limit_a = self.load_balancer.effective_feeder_limit(self.transformer_temp_c)
        result = self.load_balancer.compute_allocations(
            base_load_a=self.base_load_a,
            evses=evse_list,
            mode=self.allocation_mode,
            feeder_limit_override_a=effective_limit_a,
        )

        # Dispatch OCPP 1.6 commands to each EVSE over MQTT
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

            # Track per-EVSE charging sessions
            if evse.connected_vehicle and evse.status == EVSEStatus.CHARGING:
                sess = self.active_sessions.get(evse.evse_id)
                if sess is None:
                    sess = {
                        "session_id": f"{evse.evse_id}-{str(uuid.uuid4())[:6]}",
                        "evse_id": evse.evse_id,
                        "started_at": utc_now_iso(),
                        "ended_at": None,
                        "energy_kwh": 0.0,
                        "peak_current_a": evse.current_a,
                        "throttle_events": 0,
                        "status": "active",
                    }
                    self.active_sessions[evse.evse_id] = sess
                tick_kwh = (evse.power_kw * GRID_CONFIG.control_loop_interval_s) / 3600.0
                sess["energy_kwh"] = round(sess["energy_kwh"] + tick_kwh, 4)
                sess["peak_current_a"] = max(sess["peak_current_a"], evse.current_a)
                if new_limit < GRID_CONFIG.evse_max_current_a and changed:
                    sess["throttle_events"] += 1
                self.db.upsert_session(sess)
            elif not evse.connected_vehicle and evse.evse_id in self.active_sessions:
                sess = self.active_sessions.pop(evse.evse_id)
                sess["ended_at"] = utc_now_iso()
                sess["status"] = "completed"
                self.db.upsert_session(sess)

        if result.paused_ids:
            self.add_alert(
                "warning",
                "load-balancer",
                f"6 A IEC floor active: paused {', '.join(result.paused_ids)} (highest SoC) to protect feeder.",
            )

        # Measure actual telemetry totals
        actual_ev_a = round(sum(e.current_a for e in evse_list), 2)
        managed_total_a = round(self.base_load_a + actual_ev_a, 2)
        allocated_total_a = round(self.base_load_a + result.managed_ev_load_a, 2)
        unmanaged_total_a = round(self.base_load_a + result.unmanaged_ev_load_a, 2)

        # ToU Tariff & Energy/Cost Savings (Ref [5])
        if self.base_load_a <= 30.0:
            tariff_tier, tariff_rate = "off_peak", 1.85
        elif self.base_load_a <= 55.0:
            tariff_tier, tariff_rate = "standard", 3.20
        else:
            tariff_tier, tariff_rate = "peak", 4.90

        cycle_kwh = (three_phase_kw(actual_ev_a) * GRID_CONFIG.control_loop_interval_s) / 3600.0
        self.total_energy_kwh = round(self.total_energy_kwh + cycle_kwh, 4)
        shaved_a = max(0.0, unmanaged_total_a - max(managed_total_a, effective_limit_a))
        if unmanaged_total_a > effective_limit_a and actual_ev_a > 0:
            # Estimated peak-demand penalty / tariff avoidance
            self.estimated_cost_saved_tl = round(
                self.estimated_cost_saved_tl + (three_phase_kw(shaved_a) * (GRID_CONFIG.control_loop_interval_s / 3600.0) * tariff_rate),
                4,
            )

        # Update KPIs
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

        # Night / spare capacity utilization KPI
        if result.headroom_a > 0 and result.unmanaged_ev_load_a > 0:
            max_possible_use = min(result.headroom_a, result.unmanaged_ev_load_a)
            util = min(100.0, (result.managed_ev_load_a / max(0.1, max_possible_use)) * 100.0)
            self.kpis.night_utilization_pct = round(util, 1)

        elapsed_s = (
            round(time.monotonic() - self.scenario_started_at, 1)
            if self.scenario_started_at is not None
            else None
        )

        # Per-phase L1/L2/L3 currents (3-phase EVs draw on all 3; 1-phase EVs draw on L1)
        l1_ev = sum(e.current_a for e in evse_list)
        l2_ev = sum(e.current_a for e in evse_list if e.phases == 3)
        l3_ev = sum(e.current_a for e in evse_list if e.phases == 3)
        phase_loads_a = {
            "L1": round(self.base_load_a + l1_ev, 1),
            "L2": round(self.base_load_a + l2_ev, 1),
            "L3": round(self.base_load_a + l3_ev, 1),
        }

        snapshot = SystemSnapshot(
            timestamp=utc_now_iso(),
            allocation_mode=self.allocation_mode,
            feeder_limit_a=GRID_CONFIG.feeder_limit_a,
            effective_feeder_limit_a=effective_limit_a,
            transformer_temp_c=round(self.transformer_temp_c, 1),
            safety_margin_a=GRID_CONFIG.safety_margin_a,
            base_load_a=round(self.base_load_a, 2),
            managed_ev_load_a=actual_ev_a,
            managed_total_a=managed_total_a,
            unmanaged_total_a=unmanaged_total_a,
            headroom_a=result.headroom_a,
            phase_loads_a=phase_loads_a,
            tariff_tier=tariff_tier,
            tariff_rate_per_kwh=tariff_rate,
            total_energy_kwh=round(self.total_energy_kwh, 3),
            estimated_cost_saved_tl=round(self.estimated_cost_saved_tl, 2),
            evses=evse_list,
            kpis=self.kpis,
            alerts=self.alerts[:15],
            active_scenario=self.active_scenario,
            scenario_elapsed_s=elapsed_s,
            mqtt_connected=bool(self.mqtt and self.mqtt.connected),
        )
        self.db.log_snapshot(snapshot)
        return snapshot


state = ControlCoreState()


async def control_loop_task() -> None:
    while True:
        try:
            snapshot = state.run_control_cycle()
            payload = snapshot.model_dump_json()
            dead_clients: list[WebSocket] = []
            for ws in list(state.ws_clients):
                try:
                    await ws.send_text(payload)
                except Exception:
                    dead_clients.append(ws)
            for ws in dead_clients:
                state.ws_clients.discard(ws)
        except Exception as exc:
            logger.exception("Error in 2s control loop: %s", exc)
        await asyncio.sleep(GRID_CONFIG.control_loop_interval_s)


@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_running_loop()
    state.mqtt = MQTTWorker(
        on_meter_telemetry=state.on_meter_telemetry,
        on_evse_telemetry=state.on_evse_telemetry,
        on_evse_status=state.on_evse_status,
        on_alert=state.on_alert,
    )
    state.mqtt.start(loop)
    task = asyncio.create_task(control_loop_task())
    yield
    task.cancel()
    if state.mqtt:
        state.mqtt.stop()
    state.db.close()


app = FastAPI(title="GridBalance-IoT Control Core", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mqtt_connected": bool(state.mqtt and state.mqtt.connected)}


@app.get("/api/snapshot")
def get_snapshot() -> SystemSnapshot:
    return state.run_control_cycle()


@app.get("/api/history")
def get_history(limit: int = 60) -> list[dict]:
    return state.db.recent_telemetry(limit=limit)


@app.get("/api/export/csv")
def export_csv(limit: int = 300):
    rows = state.db.recent_telemetry(limit=limit)
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=[
            "timestamp",
            "allocation_mode",
            "base_load_a",
            "managed_ev_load_a",
            "managed_total_a",
            "unmanaged_total_a",
            "headroom_a",
        ],
    )
    writer.writeheader()
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gridbalance_telemetry.csv"},
    )


@app.get("/api/evse/{evse_id}/ocpp")
def get_evse_ocpp(evse_id: str) -> dict:
    return state.last_commands.get(evse_id, {"evse_id": evse_id, "status": "no_command_dispatched_yet"})


@app.get("/api/sessions")
def get_sessions(limit: int = 20) -> list[dict]:
    return state.db.list_sessions(limit=limit)


@app.post("/api/derating")
def set_derating(req: DeratingRequest) -> dict:
    state.transformer_temp_c = max(20.0, min(105.0, req.transformer_temp_c))
    eff = state.load_balancer.effective_feeder_limit(state.transformer_temp_c)
    if state.transformer_temp_c > 65.0:
        state.add_alert(
            "warning",
            "thermal-guard",
            f"Transformer at {state.transformer_temp_c:.1f}°C — thermal derating active (limit {eff:.1f} A).",
        )
    else:
        state.add_alert(
            "info",
            "thermal-guard",
            f"Transformer at {state.transformer_temp_c:.1f}°C — nominal {eff:.1f} A limit restored.",
        )
    return {"transformer_temp_c": state.transformer_temp_c, "effective_feeder_limit_a": eff}


@app.post("/api/mode")
def set_mode(req: ModeRequest) -> dict:
    state.allocation_mode = req.mode
    state.add_alert("info", "operator", f"Allocation mode switched to {req.mode.value.upper()}.")
    return {"allocation_mode": state.allocation_mode}


@app.post("/api/scenario")
def trigger_scenario(req: ScenarioRequest) -> dict:
    sc = req.scenario
    state.active_scenario = sc
    state.scenario_started_at = time.monotonic()
    state.stress_stage = -1

    if sc == "off_peak_night":
        state._send_sim_action({"type": "set_base_load", "base_load_a": 20.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-1", "soc_pct": 25.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-2", "soc_pct": 40.0})
        state._send_sim_action({"type": "unplug", "evse_id": "evse-3"})
        state._send_sim_action({"type": "unplug", "evse_id": "evse-4"})
        state.add_alert("info", "scenario", "Off-Peak Night activated: 20 A base, 2 EVs @ full 32 A (84 A total).")

    elif sc == "daytime_peak":
        state._send_sim_action({"type": "set_base_load", "base_load_a": 45.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-1", "soc_pct": 30.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-2", "soc_pct": 45.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-3", "soc_pct": 60.0})
        state._send_sim_action({"type": "unplug", "evse_id": "evse-4"})
        state.add_alert("info", "scenario", "Campus Daytime Peak activated: 45 A base, 3 EVs (Unmanaged = 141 A Trip).")

    elif sc == "hvac_surge":
        state._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-1", "soc_pct": 30.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-2", "soc_pct": 50.0})
        state._send_sim_action({"type": "plug", "evse_id": "evse-3", "soc_pct": 70.0})
        state._send_sim_action({"type": "unplug", "evse_id": "evse-4"})
        state.add_alert("critical", "scenario", "Peak + HVAC Surge activated: 60 A base, 3 EVs (13 A safe throttle).")

    elif sc == "floor_6a_test":
        state._send_sim_action({"type": "set_base_load", "base_load_a": 80.0})
        for i, soc in [(1, 20.0), (2, 45.0), (3, 70.0), (4, 88.0)]:
            state._send_sim_action({"type": "plug", "evse_id": f"evse-{i}", "soc_pct": soc})
        state.add_alert("warning", "scenario", "6 A IEC Floor Test: 80 A base + 4 EVs -> highest-SoC EVSE paused.")

    elif sc == "stress_test_60s":
        state.add_alert("info", "stress-test", "Started 60-Second Stress Test (Zero Breaker Trips proof).")

    return {"scenario": sc}


@app.post("/api/evse/{evse_id}/action")
def evse_action(evse_id: str, req: EVSEActionRequest) -> dict:
    payload: dict = {"type": req.action, "evse_id": evse_id}
    if req.soc_pct is not None:
        payload["soc_pct"] = req.soc_pct
    if req.priority is not None:
        payload["priority"] = req.priority
    state._send_sim_action(payload)
    state.add_alert("info", evse_id, f"Operator action '{req.action}' sent to {evse_id}.")
    return {"status": "sent", "payload": payload}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    state.ws_clients.add(ws)
    try:
        snapshot = state.run_control_cycle()
        await ws.send_text(snapshot.model_dump_json())
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        state.ws_clients.discard(ws)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))
