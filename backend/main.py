"""FastAPI Control Core entrypoint for GridBalance-IoT.

Exposes REST endpoints, WebSocket telemetry streaming, and static Web UI serving.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.control_core import ControlCoreState
from backend.mqtt_worker import MQTTWorker
from backend.ocpp_ws import handle_ocpp_websocket
from shared.config import GRID_CONFIG
from shared.models import AllocationMode, SystemSnapshot

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("gridbalance.core")

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class ModeRequest(BaseModel):
    mode: AllocationMode


class ScenarioRequest(BaseModel):
    scenario: str


class EVSEActionRequest(BaseModel):
    action: str  # "plug", "unplug", "disconnect", "reconnect", "set_soc", "set_phase"
    soc_pct: Optional[float] = None
    priority: Optional[int] = None
    phases: Optional[int] = None
    assigned_phase: Optional[str] = None


class DeratingRequest(BaseModel):
    transformer_temp_c: float


class ConfigUpdateRequest(BaseModel):
    safety_margin_a: Optional[float] = None
    tariff_rates: Optional[dict[str, float]] = None


class SimSpeedRequest(BaseModel):
    speed_multiplier: float = 1.0
    paused: bool = False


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


@app.get("/api/config")
def get_config() -> dict:
    return {
        "site_id": GRID_CONFIG.site_id,
        "feeder_limit_a": GRID_CONFIG.feeder_limit_a,
        "safety_margin_a": state.safety_margin_a,
        "allocation_mode": state.allocation_mode.value,
        "tariff_rates": state.tariff_rates,
        "sim_speed_multiplier": state.sim_speed_multiplier,
        "sim_paused": state.sim_paused,
    }


@app.post("/api/config")
def update_config(req: ConfigUpdateRequest) -> dict:
    if req.safety_margin_a is not None:
        state.safety_margin_a = max(0.5, min(15.0, req.safety_margin_a))
    if req.tariff_rates is not None:
        for k in ("off_peak", "standard", "peak"):
            if k in req.tariff_rates:
                state.tariff_rates[k] = max(0.1, float(req.tariff_rates[k]))
    state.add_alert("info", "config", "Site configuration updated.")
    return get_config()


@app.get("/api/analytics")
def get_analytics() -> dict:
    return state.get_analytics()


@app.get("/api/export/audit")
def export_audit() -> JSONResponse:
    return JSONResponse(
        content=state.get_audit_bundle(),
        headers={"Content-Disposition": "attachment; filename=gridbalance_audit.json"},
    )


@app.post("/api/sim/speed")
def set_sim_speed(req: SimSpeedRequest) -> dict:
    state.sim_speed_multiplier = max(0.5, min(10.0, req.speed_multiplier))
    state.sim_paused = req.paused
    state._send_sim_action(
        {
            "type": "set_sim_speed",
            "speed_multiplier": state.sim_speed_multiplier,
            "paused": state.sim_paused,
        }
    )
    state.add_alert(
        "info",
        "simulator",
        f"Simulation speed set to {state.sim_speed_multiplier:.1f}x ({'paused' if state.sim_paused else 'running'}).",
    )
    return {"speed_multiplier": state.sim_speed_multiplier, "paused": state.sim_paused}


@app.delete("/api/alerts")
def clear_alerts() -> dict:
    state.alerts.clear()
    return {"status": "cleared"}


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
    if req.phases is not None:
        payload["phases"] = req.phases
    if req.assigned_phase is not None:
        payload["assigned_phase"] = req.assigned_phase
    state._send_sim_action(payload)
    state.add_alert("info", evse_id, f"Operator action '{req.action}' sent to {evse_id}.")
    return {"status": "sent", "payload": payload}


@app.websocket("/ocpp/{evse_id}")
async def ocpp_endpoint(ws: WebSocket, evse_id: str) -> None:
    await handle_ocpp_websocket(ws, evse_id, state)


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
