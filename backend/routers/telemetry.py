"""Telemetry, analytics, export, config, and Prometheus /metrics endpoints."""

from __future__ import annotations

import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel

from backend.routers.security import require_api_key
from shared.config import GRID_CONFIG
from shared.models import SystemSnapshot

router = APIRouter()


class ConfigUpdateRequest(BaseModel):
    safety_margin_a: Optional[float] = None
    tariff_rates: Optional[dict[str, float]] = None


@router.get("/api/health")
def health(request: Request) -> dict:
    core = request.app.state.core
    return {
        "status": "ok",
        "version": "3.11.0",
        "mqtt_connected": bool(core.mqtt and core.mqtt.connected),
        "total_cycles": core.kpis.total_cycles,
        "active_evses": sum(1 for e in core.evses.values() if e.connected_vehicle),
        "active_scenario": core.active_scenario,
        "dataset_hour": core.dataset_hour,
        "feeder_limit_a": GRID_CONFIG.feeder_limit_a,
    }


@router.get("/api/summary")
def get_summary(request: Request) -> dict:
    from shared.config import three_phase_kw

    core = request.app.state.core
    snap = core.run_control_cycle()
    analytics = core.get_analytics()
    gross_load_a = max(0.1, snap.base_load_a + snap.managed_ev_load_a)
    conn_evs = [e for e in snap.evses if e.connected_vehicle]
    avg_soc = round(sum(e.soc_pct for e in conn_evs) / max(1, len(conn_evs)), 1) if conn_evs else 0.0
    ready_evs = sum(1 for e in conn_evs if e.soc_pct >= e.target_soc_pct)
    return {
        "version": "3.11.0",
        "active_scenario": snap.active_scenario,
        "dataset_hour": snap.dataset_hour,
        "allocation_mode": snap.allocation_mode.value,
        "feeder_limit_a": snap.feeder_limit_a,
        "effective_feeder_limit_a": snap.effective_feeder_limit_a,
        "managed_total_a": snap.managed_total_a,
        "managed_power_kw": snap.managed_power_kw,
        "unmanaged_power_kw": snap.unmanaged_power_kw,
        "solar_kw": three_phase_kw(snap.solar_generation_a, snap.voltage_v),
        "net_base_kw": three_phase_kw(snap.net_base_load_a, snap.voltage_v),
        "solar_share_pct": round(min(100.0, (snap.solar_generation_a / gross_load_a) * 100.0), 1),
        "avg_soc_pct": avg_soc,
        "ready_evs": ready_evs,
        "exceedance_pct": snap.kpis.exceedance_pct,
        "co2_avoided_kg": analytics["co2_avoided_kg"],
        "grid_co2_kg_per_kwh": 0.42,
        "estimated_cost_saved_tl": analytics["estimated_cost_saved_tl"],
        "active_chargers": analytics["active_chargers"],
    }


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
        "version": "2.9.0",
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
            {"id": "uci_kaggle_24h", "name": "UCI / Kaggle Smart Meter 24h (400V 3P Scaled)", "file": "data/uci_kaggle_24h.json"},
        ],
    }


@router.get("/api/datasets/{dataset_id}")
def get_dataset_detail(dataset_id: str) -> dict:
    import json
    from pathlib import Path

    fname = "uci_kaggle_24h.json" if dataset_id == "uci_kaggle_24h" else "istanbul_campus_dataset.json"
    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / fname
    return json.loads(ds_path.read_text(encoding="utf-8"))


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


@router.get("/api/fleet/profiles")
def get_fleet_profiles() -> dict:
    import json
    from pathlib import Path

    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / "istanbul_campus_dataset.json"
    data = json.loads(ds_path.read_text(encoding="utf-8"))
    return {"site_name": data.get("site_name"), "ev_fleet": data.get("ev_fleet", {})}


@router.get("/api/solar/forecast")
def get_solar_forecast(request: Request) -> dict:
    import json
    from pathlib import Path
    from shared.config import three_phase_kw

    core = request.app.state.core
    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / "istanbul_campus_dataset.json"
    samples = json.loads(ds_path.read_text(encoding="utf-8")).get("samples", [])
    idx = core.dataset_index % max(1, len(samples))
    next_steps = [
        {"hour": samples[(idx + i) % len(samples)]["hour"], "solar_a": samples[(idx + i) % len(samples)]["solar_a"], "solar_kw": three_phase_kw(samples[(idx + i) % len(samples)]["solar_a"], core.voltage_v)}
        for i in range(3)
    ] if samples else []
    peak = max(samples, key=lambda s: s.get("solar_a", 0.0), default={"hour": "12:00", "solar_a": 27.4})
    peak_kw = three_phase_kw(peak["solar_a"], core.voltage_v)
    total_kwh = round(sum(three_phase_kw(s.get("solar_a", 0.0), core.voltage_v) for s in samples), 2)
    return {
        "peak_solar_hour": peak["hour"],
        "peak_solar_a": peak["solar_a"],
        "peak_solar_kw": peak_kw,
        "total_solar_kwh_24h": total_kwh,
        "next_intervals": next_steps,
    }


@router.get("/api/tariffs/epdk")
def get_epdk_tariffs(request: Request) -> dict:
    core = request.app.state.core
    active_tier, active_rate = core._tou_tariff()
    peak_rate = core.tariff_rates["peak"]
    off_peak_rate = core.tariff_rates["off_peak"]
    savings_pct = round(((peak_rate - off_peak_rate) / max(0.01, peak_rate)) * 100.0, 1)
    return {
        "reference": "EPDK 3-Time ToU (TR)",
        "co2_factor_kg_per_kwh": 0.42,
        "active_tier": active_tier,
        "active_rate_tl_per_kwh": active_rate,
        "peak_vs_off_peak_savings_pct": savings_pct,
        "windows": {
            "off_peak": {"hours": "22:00-06:00", "rate_tl_per_kwh": off_peak_rate},
            "standard": {"hours": "06:00-17:00", "rate_tl_per_kwh": core.tariff_rates["standard"]},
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
    return request.app.state.core.last_commands.get(
        evse_id, {"evse_id": evse_id, "status": "no_command_dispatched_yet"}
    )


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
    return {
        "site_id": GRID_CONFIG.site_id,
        "feeder_limit_a": GRID_CONFIG.feeder_limit_a,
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
        core.safety_margin_a = max(0.5, min(15.0, req.safety_margin_a))
    if req.tariff_rates is not None:
        for k in ("off_peak", "standard", "peak"):
            if k in req.tariff_rates:
                core.tariff_rates[k] = max(0.1, float(req.tariff_rates[k]))
    core.add_alert("info", "config", "Site configuration updated.")
    return get_config(request)


@router.get("/api/analytics")
def get_analytics(request: Request) -> dict:
    return request.app.state.core.get_analytics()


@router.get("/api/analytics/efficiency")
def get_efficiency_analytics(request: Request) -> dict:
    core = request.app.state.core
    snap = core.run_control_cycle()
    analytics = core.get_analytics()
    gross_load_a = max(0.1, snap.base_load_a + snap.managed_ev_load_a)
    peak_shaving_kw = round(max(0.0, snap.unmanaged_power_kw - snap.managed_power_kw), 2)
    return {
        "version": "3.13.0",
        "peak_shaving_kw": peak_shaving_kw,
        "load_factor_pct": analytics.get("load_factor_pct", 0.0),
        "solar_share_pct": round(min(100.0, (snap.solar_generation_a / gross_load_a) * 100.0), 1),
        "epdk_peak_savings_pct": 62.2,
    }


@router.get("/api/system/overview")
def get_system_overview(request: Request) -> dict:
    summary = get_summary(request)
    epdk = get_epdk_tariffs(request)
    eff = get_efficiency_analytics(request)
    return {
        "version": "3.19.0",
        "health_status": "ok",
        "active_scenario": summary["active_scenario"],
        "dataset_hour": summary["dataset_hour"],
        "epdk_active_tier": epdk["active_tier"],
        "epdk_rate_tl_per_kwh": epdk["active_rate_tl_per_kwh"],
        "peak_shaving_kw": eff["peak_shaving_kw"],
        "solar_share_pct": summary["solar_share_pct"],
        "avg_soc_pct": summary["avg_soc_pct"],
        "co2_avoided_kg": summary["co2_avoided_kg"],
    }


@router.get("/api/system/endpoints")
def get_system_endpoints() -> dict:
    return {
        "version": "3.20.0",
        "architecture": "4-Tier IoT (Edge <-> MQTT v5 <-> FastAPI <-> Web UI)",
        "endpoints": [
            "/api/health",
            "/api/summary",
            "/api/system/overview",
            "/api/system/endpoints",
            "/api/system/kpis",
            "/api/tariffs/epdk",
            "/api/solar/forecast",
            "/api/datasets",
            "/api/fleet/profiles",
            "/api/analytics/efficiency",
            "/api/export/csv",
            "/api/export/audit",
            "/api/export/ocpp",
            "/api/export/config",
            "/metrics",
        ],
    }


@router.get("/api/system/kpis")
def get_system_kpis(request: Request) -> dict:
    snap = request.app.state.core.run_control_cycle()
    k = snap.kpis
    return {
        "version": "3.21.0",
        "targets": {
            "exceedance_pct": "<= 0.0%",
            "throttle_latency_ms": "< 2000 ms",
            "off_peak_utilization_pct": "> 90%",
            "lwt_recovery_s": "< 6.0 s",
        },
        "measured": {
            "exceedance_pct": k.exceedance_pct,
            "avg_throttle_latency_ms": k.avg_throttle_latency_ms,
            "off_peak_utilization_pct": k.night_utilization_pct,
            "lwt_recovery_s": k.last_offline_recovery_s,
        },
        "all_targets_met": k.exceedance_pct == 0.0 and k.avg_throttle_latency_ms < 2000.0,
    }


@router.get("/api/system/report")
def get_system_report(request: Request) -> JSONResponse:
    report = {
        "version": "3.22.0",
        "overview": get_system_overview(request),
        "kpis": get_system_kpis(request),
        "epdk_tariffs": get_epdk_tariffs(request),
        "solar_forecast": get_solar_forecast(request),
    }
    return JSONResponse(
        content=report,
        headers={"Content-Disposition": "attachment; filename=gridbalance_executive_report.json"},
    )


@router.get("/api/system/timeline")
def get_system_timeline(request: Request) -> dict:
    import json
    from pathlib import Path
    from shared.config import three_phase_kw

    core = request.app.state.core
    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / "istanbul_campus_dataset.json"
    samples = json.loads(ds_path.read_text(encoding="utf-8")).get("samples", [])
    rows = []
    for s in samples:
        hour_int = int(str(s.get("hour", "12")).split(":")[0])
        tier = "off_peak" if (hour_int >= 22 or hour_int < 6) else ("peak" if 17 <= hour_int < 22 else "standard")
        base_a = float(s.get("base_load_a", 40.0))
        solar_a = float(s.get("solar_a", 0.0))
        rows.append({
            "hour": s.get("hour"),
            "base_load_a": base_a,
            "solar_a": solar_a,
            "solar_kw": three_phase_kw(solar_a, core.voltage_v),
            "epdk_tier": tier,
            "rate_tl_per_kwh": core.tariff_rates[tier],
            "recommended_ev_cap_a": round(max(6.0, min(96.0, 99.0 - base_a + solar_a)), 1),
        })
    return {"version": "3.22.0", "count": len(rows), "timeline": rows}


@router.get("/api/export/audit")
def export_audit(request: Request) -> JSONResponse:
    return JSONResponse(
        content=request.app.state.core.get_audit_bundle(),
        headers={"Content-Disposition": "attachment; filename=gridbalance_audit.json"},
    )


@router.get("/api/export/ocpp")
def export_ocpp(request: Request) -> JSONResponse:
    core = request.app.state.core
    return JSONResponse(
        content={"version": "3.11.0", "count": len(core.ocpp_log), "logs": core.ocpp_log[:100]},
        headers={"Content-Disposition": "attachment; filename=gridbalance_ocpp_logs.json"},
    )


@router.get("/api/export/config")
def export_config(request: Request) -> JSONResponse:
    cfg = get_config(request)
    cfg.update({"version": "3.11.0", "epdk_co2_factor_kg_per_kwh": 0.42})
    return JSONResponse(
        content=cfg,
        headers={"Content-Disposition": "attachment; filename=gridbalance_config.json"},
    )


@router.delete("/api/alerts", dependencies=[Depends(require_api_key)])
def clear_alerts(request: Request) -> dict:
    request.app.state.core.alerts.clear()
    return {"status": "cleared"}


@router.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics(request: Request) -> str:
    return request.app.state.core.format_prometheus_metrics()


@router.get("/api/sites")
def list_sites(request: Request) -> list[dict]:
    core = request.app.state.core
    snap = core.run_control_cycle()
    active_evses = sum(1 for e in snap.evses if e.connected_vehicle)
    return [
        {
            "site_id": GRID_CONFIG.site_id,
            "name": "Istanbul Aydın University · Engineering Block A",
            "feeder_limit_a": snap.effective_feeder_limit_a,
            "managed_total_a": snap.managed_total_a,
            "active_evses": active_evses,
            "v2g_total_a": snap.v2g_total_a,
            "status": "online" if snap.mqtt_connected else "standby",
        }
    ]
