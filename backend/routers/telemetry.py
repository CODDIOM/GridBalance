"""Telemetry, analytics, export, config, and Prometheus /metrics endpoints."""

from __future__ import annotations

import csv
import io
import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict

from backend.routers.security import require_api_key
from backend.settings import environment, is_production
from shared.config import APP_VERSION, GRID_CONFIG
from shared.models import SystemSnapshot

router = APIRouter()

class ConfigUpdateRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    safety_margin_a: Optional[float] = None
    tariff_rates: Optional[dict[str, float]] = None

@router.get("/api/health")
def health(request: Request) -> dict:
    core = request.app.state.core
    return {
        "status": "ok",
        "version": APP_VERSION,
        "environment": environment(),
        "mqtt_connected": bool(core.mqtt and core.mqtt.connected),
        "database_ok": core.db.ping(),
        "total_cycles": core.kpis.total_cycles,
        "active_evses": sum(1 for e in core.evses.values() if e.connected_vehicle),
        "ready_ev_count": sum(1 for e in core.evses.values() if e.connected_vehicle and e.soc_pct >= e.target_soc_pct),
        "active_scenario": core.active_scenario,
        "dataset_hour": core.dataset_hour,
        "feeder_limit_a": core.feeder_limit_a,
        "effective_feeder_limit_a": core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v),
        "uptime_s": round(core.uptime_s(), 1),
        "control_loop_age_s": (None if core.loop_age_s() is None else round(core.loop_age_s(), 2)),
        "grid_quality_status": core._grid_quality_status(),
        "frequency_hz": round(50.0 - max(0.0, (400.0 - core.voltage_v) * 0.005), 2),
        "power_factor": 0.98,
        "transformer_temp_c": round(core.transformer_temp_c, 1),
        "voltage_v": round(core.voltage_v, 1),
        "active_chargers": sum(1 for e in core.evses.values() if e.status.value == "charging"),
        "bess_soc_pct": round(core.bess_soc_pct, 1),
        "managed_total_a": round(core.base_load_a, 2),
        "base_load_a": round(core.base_load_a, 2),
        "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2),
        "solar_generation_a": round(core.solar_generation_a, 2),
        "bess_discharge_a": round(core.bess_discharge_a, 2),
        "v2g_total_a": round(sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline"), 2),
    }


@router.get("/api/health/live")
def health_live(request: Request) -> dict:
    """Lightweight liveness probe: always 200 as long as the process is up."""
    import datetime as _dt
    core = request.app.state.core
    loop_age = core.loop_age_s()
    return {
        "status": "alive",
        "version": APP_VERSION,
        "environment": environment(),
        "mqtt_connected": bool(core.mqtt and core.mqtt.connected),
        "timestamp": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "uptime_s": round(core.uptime_s(), 1),
        "control_loop_age_s": (None if loop_age is None else round(loop_age, 2)),
        "grid_quality_status": core._grid_quality_status(),
        "frequency_hz": round(50.0 - max(0.0, (400.0 - core.voltage_v) * 0.005), 2),
        "power_factor": 0.98,
        "transformer_temp_c": round(core.transformer_temp_c, 1),
        "voltage_v": round(core.voltage_v, 1),
        "active_chargers": sum(1 for e in core.evses.values() if e.status.value == "charging"),
                "bess_soc_pct": round(core.bess_soc_pct, 1),
        "effective_feeder_limit_a": core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v),
        "managed_total_a": round(core.base_load_a, 2),
        "base_load_a": round(core.base_load_a, 2),
        "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2),
        "solar_generation_a": round(core.solar_generation_a, 2),
        "bess_discharge_a": round(core.bess_discharge_a, 2),
        "v2g_total_a": round(sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline"), 2),
        "net_base_load_a": round(max(0.0, core.base_load_a - core.solar_generation_a - core.bess_discharge_a - sum(e.v2g_discharge_a for e in core.evses.values() if e.v2g_enabled and e.connected_vehicle and e.soc_pct > 25.0 and e.status.value != "offline")), 2),
    }



@router.get("/api/health/ready")
def health_ready(request: Request) -> JSONResponse:
    """Liveness/readiness probe: 503 unless the database is reachable and MQTT is healthy."""
    core = request.app.state.core
    db_ok = core.db.ping()
    mqtt_ok = bool(core.mqtt and core.mqtt.connected)
    require_mqtt = os.getenv(
        "GRIDBALANCE_REQUIRE_MQTT", "1" if is_production() else "0"
    ).strip().lower() in {"1", "true", "yes"}
    loop_age = core.loop_age_s()
    startup_grace_s = 15.0
    max_loop_age_s = max(6.0, GRID_CONFIG.control_loop_interval_s * 3.0)
    loop_ok = (
        loop_age is not None and loop_age <= max_loop_age_s
    ) or (loop_age is None and core.uptime_s() < startup_grace_s)
    ready = db_ok and loop_ok and (mqtt_ok or not require_mqtt)
    status = "ok" if ready and mqtt_ok else "degraded" if ready else "unhealthy"
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": status,
            "version": APP_VERSION,
            "environment": environment(),
            "checks": {
                "database": db_ok,
                "mqtt": mqtt_ok,
                "mqtt_required": require_mqtt,
                "control_loop": loop_ok,
                "control_loop_age_s": loop_age,
                "uptime_s": core.uptime_s(),
                "total_cycles": core.kpis.total_cycles,
                "transformer_temp_c": round(core.transformer_temp_c, 1),
                "voltage_v": round(core.voltage_v, 1),
                "effective_feeder_limit_a": core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v),
                "managed_total_a": round(core.base_load_a, 2),
                "base_load_a": round(core.base_load_a, 2),
                "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2),
            },
        },
    )

def build_summary_payload(core: Any, snap: SystemSnapshot) -> dict:
    from shared.config import three_phase_kw

    analytics = core.get_analytics()
    gross_load_a = max(0.1, snap.base_load_a + snap.managed_ev_load_a)
    conn_evs = [e for e in snap.evses if e.connected_vehicle]
    avg_soc = round(sum(e.soc_pct for e in conn_evs) / max(1, len(conn_evs)), 1) if conn_evs else 0.0
    ready_evs = sum(1 for e in conn_evs if e.soc_pct >= e.target_soc_pct)
    return {
        "version": APP_VERSION,
        "active_scenario": snap.active_scenario,
        "dataset_hour": snap.dataset_hour,
        "allocation_mode": snap.allocation_mode.value,
        "feeder_limit_a": snap.feeder_limit_a,
        "effective_feeder_limit_a": snap.effective_feeder_limit_a,
        "managed_total_a": snap.managed_total_a,
        "base_load_a": snap.base_load_a,
        "headroom_a": snap.headroom_a,
        "v2g_total_a": round(snap.v2g_total_a, 2),
        "managed_power_kw": snap.managed_power_kw,
        "unmanaged_power_kw": snap.unmanaged_power_kw,
        "solar_kw": three_phase_kw(snap.solar_generation_a, snap.voltage_v),
        "solar_generation_a": snap.solar_generation_a,
        "bess_discharge_a": snap.bess_discharge_a,
        "bess_soc_pct": round(snap.bess_soc_pct, 1),
        "net_base_load_a": snap.net_base_load_a,
        "net_base_kw": three_phase_kw(snap.net_base_load_a, snap.voltage_v),
        "solar_share_pct": round(min(100.0, (snap.solar_generation_a / gross_load_a) * 100.0), 1),
        "avg_soc_pct": avg_soc,
        "ready_evs": ready_evs,
        "exceedance_pct": snap.kpis.exceedance_pct,
        "co2_avoided_kg": analytics.get("co2_avoided_kg", 0.0),
        "peak_shaved_a": analytics.get("peak_shaved_a", 0.0),
        "co2_avoided_trees_eq": analytics.get("co2_avoided_trees_eq", 0.0),
        "peak_shaving_kw": analytics.get("peak_shaving_kw", 0.0),
        "grid_co2_kg_per_kwh": 0.42,
        "estimated_cost_saved_tl": analytics.get("estimated_cost_saved_tl", 0.0),
        "active_chargers": analytics.get("active_chargers", 0),
        "tariff_tier": snap.tariff_tier,
        "tariff_rate_per_kwh": snap.tariff_rate_per_kwh,
        "total_energy_kwh": snap.total_energy_kwh,
        "phase_loads_a": snap.phase_loads_a,
        "auto_bess_enabled": snap.auto_bess_enabled,
        "auto_thermal_enabled": snap.auto_thermal_enabled,
        "phase_imbalance_a": snap.phase_imbalance_a,
        "mqtt_connected": snap.mqtt_connected,
        "agent_mode": snap.agent_mode,
        "agent_apply_count": snap.agent_apply_count,
        "agent_insight_count": len(snap.agent_insights or []),
        "transformer_temp_c": snap.transformer_temp_c,
        "voltage_v": snap.voltage_v,
        "frequency_hz": round(50.0 - max(0.0, (400.0 - core.voltage_v) * 0.005), 2),
        "power_factor": 0.98,
    }

@router.get("/api/summary")
def get_summary(request: Request) -> dict:
    core = request.app.state.core
    return build_summary_payload(core, core.run_control_cycle())

@router.get("/api/benchmark")
def get_benchmark(request: Request) -> dict:
    core = request.app.state.core
    k = core.kpis
    checks = {
        "exceedance_zero": k.exceedance_pct == 0.0,
        "latency_under_2s": k.avg_throttle_latency_ms < 2000.0,
        "lwt_under_6s": (k.last_offline_recovery_s or 0.0) < 6.0,
    }
    return {
        "version": APP_VERSION,
        "overall_status": "PASS" if all(checks.values()) else "WARN",
        "checks": checks,
        "kpis": k.model_dump(),
    }

@router.get("/api/datasets")
def get_datasets() -> dict:
    return {
        "co2_factor_kg_per_kwh": 0.42,
        "tariff_reference": "EPDK 3-Time ToU (TR)",
        "datasets": [
            {"id": "istanbul_campus", "name": "Istanbul Aydin Univ. Campus Feeder (24h)", "file": "data/istanbul_campus_dataset.json"},
            {"id": "uci_kaggle_24h", "name": "UCI / Kaggle Electric Power + Solar Plant 1 (24h)", "file": "data/uci_kaggle_24h.json"},
            {"id": "smart_home_24h", "name": "Kaggle Smart Home + Weather PV Cluster (24h)", "file": "data/smart_home_24h.json"},
        ],
    }

@router.get("/api/datasets/{dataset_id}")
def get_dataset_detail(dataset_id: str) -> dict:
    import json
    from pathlib import Path

    file_map = {
        "uci_kaggle_24h": "uci_kaggle_24h.json",
        "smart_home_24h": "smart_home_24h.json",
    }
    fname = file_map.get(dataset_id, "istanbul_campus_dataset.json")
    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / fname
    try:
        data = json.loads(ds_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"error": "dataset not found", "dataset_id": dataset_id}
    if not isinstance(data, dict):
        return {"error": "invalid dataset", "dataset_id": dataset_id}
    return data

@router.post("/api/dataset/hour", dependencies=[Depends(require_api_key)])
def scrub_dataset_hour(request: Request, hour: int = 12) -> dict:
    from backend.scenario_orchestrator import load_dataset_by_name

    core = request.app.state.core
    h = max(0, min(23, int(hour)))
    if not core.dataset_samples:
        core.dataset_samples = load_dataset_by_name("istanbul_campus")
    target = f"{h:02d}:00"
    idx = next((i for i, s in enumerate(core.dataset_samples) if str(s.get("hour", "")).startswith(f"{h:02d}")), h % max(1, len(core.dataset_samples)))
    core.dataset_index = idx
    core.dataset_hour = target
    core.active_scenario = "real_data_replay"
    core.run_control_cycle()
    return {"status": "scrubbed", "hour": target, "dataset_index": idx}

EV_VEHICLE_CATALOG: dict[str, dict[str, float | int]] = {
    "Togg T10X": {"battery_kwh": 88.5, "phases": 3, "default_soc_pct": 24},
    "Tesla Model 3": {"battery_kwh": 60.0, "phases": 3, "default_soc_pct": 36},
    "Tesla Model Y LR": {"battery_kwh": 75.0, "phases": 3, "default_soc_pct": 32},
    "Renault Zoe": {"battery_kwh": 52.0, "phases": 3, "default_soc_pct": 48},
    "Renault Megane E-Tech": {"battery_kwh": 60.0, "phases": 3, "default_soc_pct": 34},
    "BYD Atto 3": {"battery_kwh": 60.4, "phases": 1, "default_soc_pct": 19},
    "Hyundai Ioniq 5": {"battery_kwh": 77.4, "phases": 3, "default_soc_pct": 28},
    "Hyundai Ioniq 6": {"battery_kwh": 77.4, "phases": 3, "default_soc_pct": 30},
    "Kia EV6": {"battery_kwh": 77.4, "phases": 3, "default_soc_pct": 26},
    "Volvo EX30": {"battery_kwh": 69.0, "phases": 3, "default_soc_pct": 35},
    "VW ID.4 Pro": {"battery_kwh": 77.0, "phases": 3, "default_soc_pct": 33},
    "BMW iX1": {"battery_kwh": 64.7, "phases": 3, "default_soc_pct": 40},
    "MG4 Electric": {"battery_kwh": 64.0, "phases": 3, "default_soc_pct": 29},
}

@router.get("/api/fleet/profiles")
def get_fleet_profiles() -> dict:
    import json
    from pathlib import Path

    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / "istanbul_campus_dataset.json"
    try:
        data = json.loads(ds_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {"site_name": data.get("site_name"), "ev_fleet": data.get("ev_fleet", {}), "catalog": EV_VEHICLE_CATALOG}

@router.get("/api/solar/forecast")
def get_solar_forecast(request: Request) -> dict:
    import json
    from pathlib import Path

    from shared.config import three_phase_kw

    core = request.app.state.core
    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / "istanbul_campus_dataset.json"
    samples: list[dict[str, Any]] = []
    try:
        raw = json.loads(ds_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw_samples = raw.get("samples", [])
            if isinstance(raw_samples, list):
                samples = [s for s in raw_samples if isinstance(s, dict)]
    except (OSError, json.JSONDecodeError):
        samples = []
    idx = core.dataset_index % max(1, len(samples))
    next_steps: list[dict[str, Any]] = []
    if samples:
        for i in range(3):
            try:
                s = samples[(idx + i) % len(samples)]
                solar_a = float(s.get("solar_a", 0.0))
                next_steps.append(
                    {"hour": s.get("hour"), "solar_a": solar_a, "solar_kw": three_phase_kw(solar_a, core.voltage_v)}
                )
            except (TypeError, ValueError, KeyError, IndexError):
                continue
    peak: dict[str, Any] = max(samples, key=lambda s: s.get("solar_a", 0.0), default={"hour": "12:00", "solar_a": 27.4}) if samples else {"hour": "12:00", "solar_a": 27.4}
    try:
        peak_solar_a = float(peak.get("solar_a", 27.4))
    except (TypeError, ValueError):
        peak_solar_a = 27.4
    peak_kw = three_phase_kw(peak_solar_a, core.voltage_v)
    total_kwh = 0.0
    for s in samples:
        try:
            total_kwh += three_phase_kw(float(s.get("solar_a", 0.0)), core.voltage_v)
        except (TypeError, ValueError):
            continue
    total_kwh = round(total_kwh, 2)
    return {
        "peak_solar_hour": peak.get("hour", "12:00"),
        "peak_solar_a": peak.get("solar_a", 27.4),
        "peak_solar_kw": peak_kw,
        "total_solar_kwh_24h": total_kwh,
        "next_intervals": next_steps,
    }

@router.get("/api/tariffs/epdk")
def get_epdk_tariffs(request: Request) -> dict:
    core = request.app.state.core
    active_tier, active_rate = core._tou_tariff()
    peak_rate = core.tariff_rates.get("peak", 4.90)
    off_peak_rate = core.tariff_rates.get("off_peak", 1.85)
    savings_pct = round(((peak_rate - off_peak_rate) / max(0.01, peak_rate)) * 100.0, 1)
    return {
        "reference": "EPDK 3-Time ToU (TR)",
        "co2_factor_kg_per_kwh": 0.42,
        "active_tier": active_tier,
        "active_rate_tl_per_kwh": active_rate,
        "peak_vs_off_peak_savings_pct": savings_pct,
        "windows": {
            "off_peak": {"hours": "22:00-06:00", "rate_tl_per_kwh": off_peak_rate},
            "standard": {"hours": "06:00-17:00", "rate_tl_per_kwh": core.tariff_rates.get("standard", 3.20)},
            "peak": {"hours": "17:00-22:00", "rate_tl_per_kwh": peak_rate},
        },
    }

@router.get("/api/snapshot")
def get_snapshot(request: Request) -> SystemSnapshot:
    return request.app.state.core.run_control_cycle()

@router.get("/api/history")
def get_history(request: Request, limit: int = 60) -> list[dict]:
    return request.app.state.core.db.recent_telemetry(limit=limit)

@router.get("/api/export/csv")
def export_csv(request: Request, limit: int = 300, mode: Optional[str] = None):
    rows = request.app.state.core.db.recent_telemetry(limit=limit)
    if mode:
        rows = [r for r in rows if r.get("allocation_mode") == mode]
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

@router.get("/api/evse/{evse_id}/ocpp")
def get_evse_ocpp(request: Request, evse_id: str) -> dict:
    command = request.app.state.core.last_commands.get(
        evse_id, {"evse_id": evse_id, "status": "no_command_dispatched_yet"}
    )
    if isinstance(command, dict) and isinstance(command.get("ocpp_profile"), dict):
        return command["ocpp_profile"]
    return command

@router.get("/api/ocpp/logs")
def get_ocpp_logs(request: Request) -> list[dict]:
    return request.app.state.core.ocpp_log[:25]

@router.delete("/api/ocpp/logs", dependencies=[Depends(require_api_key)])
def clear_ocpp_logs(request: Request) -> dict:
    request.app.state.core.ocpp_log.clear()
    return {"cleared": True}

@router.get("/api/sessions")
def get_sessions(
    request: Request,
    limit: int = 20,
    evse_id: Optional[str] = None,
    status: Optional[str] = None,
) -> list[dict]:
    return request.app.state.core.db.list_sessions(limit=limit, evse_id=evse_id, status=status)

@router.get("/api/sessions/export")
def export_sessions_csv(request: Request, limit: int = 200) -> StreamingResponse:
    rows = request.app.state.core.db.list_sessions(limit=limit)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["session_id", "evse_id", "energy_kwh", "cost_tl", "peak_current_a", "throttle_events", "status"])
    for r in rows:
        writer.writerow([r["session_id"], r["evse_id"], r["energy_kwh"], r.get("cost_tl", 0.0), r["peak_current_a"], r["throttle_events"], r["status"]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gridbalance_sessions.csv"},
    )

@router.get("/api/forecast")
def get_forecast(request: Request) -> dict:
    return request.app.state.core.get_forecast()

@router.get("/api/billing")
def get_billing(request: Request) -> dict:
    return request.app.state.core.get_billing()

@router.get("/api/config")
def get_config(request: Request) -> dict:
    core = request.app.state.core
    cfg = core.load_balancer.config
    return {
        "site_id": cfg.site_id,
        "feeder_limit_a": cfg.feeder_limit_a,
        "safety_margin_a": core.safety_margin_a,
        "allocation_mode": core.allocation_mode.value,
        "tariff_rates": core.tariff_rates,
        "sim_speed_multiplier": core.sim_speed_multiplier,
        "sim_paused": core.sim_paused,
    }

@router.post("/api/config", dependencies=[Depends(require_api_key)])
def update_config(request: Request, req: ConfigUpdateRequest) -> dict:
    core = request.app.state.core
    if req.safety_margin_a is not None:
        core.set_safety_margin(round(max(0.5, min(20.0, req.safety_margin_a)), 1))
    if req.tariff_rates is not None:
        for k in ("off_peak", "standard", "peak"):
            if k in req.tariff_rates:
                core.tariff_rates[k] = round(max(0.1, min(25.0, float(req.tariff_rates[k]))), 2)
    core.add_alert("info", "config", "Site configuration updated.")
    core.run_control_cycle()
    return get_config(request)

@router.get("/api/analytics")
def get_analytics(request: Request) -> dict:
    return request.app.state.core.get_analytics()
