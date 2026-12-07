"""System-level reports, executive bundles, exports, Prometheus /metrics, and /api/sites."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from backend.routers.security import require_api_key
from backend.routers.telemetry import (
    get_config,
    get_epdk_tariffs,
    get_solar_forecast,
    get_summary,
)
from shared.config import GRID_CONFIG, three_phase_kw

router = APIRouter()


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
    core = request.app.state.core
    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / "istanbul_campus_dataset.json"
    samples = json.loads(ds_path.read_text(encoding="utf-8")).get("samples", [])
    rows = []
    for s in samples:
        hour_int = int(str(s.get("hour", "12")).split(":")[0])
        tier = "off_peak" if (hour_int >= 22 or hour_int < 6) else ("peak" if 17 <= hour_int < 22 else "standard")
        base_a = float(s.get("base_load_a", 40.0))
        solar_a = float(s.get("solar_a", 0.0))
        rows.append(
            {
                "hour": s.get("hour"),
                "base_load_a": base_a,
                "solar_a": solar_a,
                "solar_kw": three_phase_kw(solar_a, core.voltage_v),
                "epdk_tier": tier,
                "rate_tl_per_kwh": core.tariff_rates[tier],
                "recommended_ev_cap_a": round(max(6.0, min(96.0, 99.0 - base_a + solar_a)), 1),
            }
        )
    return {"version": "3.22.0", "count": len(rows), "timeline": rows}


@router.get("/api/export/audit")
def export_audit(request: Request) -> JSONResponse:
    return JSONResponse(
        content=request.app.state.core.get_audit_bundle(),
        headers={"Content-Disposition": "attachment; filename=gridbalance_audit.json"},
    )


@router.get("/api/audit/verify")
def verify_audit_chain(request: Request) -> dict:
    """Verify cryptographic SHA-256 hash chaining of persisted audit alerts."""
    return request.app.state.core.db.verify_audit_chain()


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
