"""System-level reports, executive bundles, exports, Prometheus /metrics, and /api/sites."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from backend.backup import (
    BACKUP_PREFIX,
    offsite_backup,
    scheduled_backup,
    upload_backup,
)
from backend.routers.security import get_operator, require_admin
from backend.routers.telemetry import (
    build_summary_payload,
    get_config,
    get_epdk_tariffs,
    get_solar_forecast,
)
from backend.settings import (
    backup_compressed,
    backup_directory,
    backup_keep,
    backup_offsite_enabled,
    environment,
)
from shared.config import APP_VERSION, three_phase_kw
from shared.models import SystemSnapshot

router = APIRouter()


def _efficiency_payload(core: Any, snap: SystemSnapshot) -> dict:
    analytics = core.get_analytics()
    gross_load_a = max(0.1, snap.base_load_a + snap.managed_ev_load_a)
    peak_shaving_kw = round(max(0.0, snap.unmanaged_power_kw - snap.managed_power_kw), 2)
    peak_rate = float(core.tariff_rates.get("peak", 4.90))
    off_peak_rate = float(core.tariff_rates.get("off_peak", 1.85))
    savings_pct = round(((peak_rate - off_peak_rate) / max(0.01, peak_rate)) * 100.0, 1)
    return {
        "version": APP_VERSION,
        "peak_shaving_kw": peak_shaving_kw,
        "load_factor_pct": analytics.get("feeder_load_factor_pct", 0.0),
        "solar_share_pct": round(min(100.0, (snap.solar_generation_a / gross_load_a) * 100.0), 1),
        "epdk_peak_savings_pct": savings_pct,
        "co2_avoided_kg": round(snap.total_energy_kwh * 0.42, 2),
        "co2_avoided_trees_eq": round((snap.total_energy_kwh * 0.42) / 21.0, 3),
        "total_energy_kwh": snap.total_energy_kwh,
        "estimated_cost_saved_tl": snap.estimated_cost_saved_tl,
        "peak_shaved_a": round(core.peak_shaved_a, 2),
        "managed_total_a": round(snap.managed_total_a, 2),
        "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2),
    }


@router.get("/api/analytics/efficiency")
def get_efficiency_analytics(request: Request) -> dict:
    core = request.app.state.core
    return _efficiency_payload(core, core.run_control_cycle())


def _overview_payload(request: Request, snap: SystemSnapshot) -> dict:
    core = request.app.state.core
    summary = build_summary_payload(core, snap)
    epdk = get_epdk_tariffs(request)
    eff = _efficiency_payload(core, snap)
    return {
        "version": APP_VERSION,
        "environment": environment(),
        "health_status": "ok",
        "active_scenario": summary.get("active_scenario"),
        "dataset_hour": summary.get("dataset_hour"),
        "epdk_active_tier": epdk.get("active_tier"),
        "epdk_rate_tl_per_kwh": epdk.get("active_rate_tl_per_kwh"),
        "peak_shaving_kw": eff.get("peak_shaving_kw", 0.0),
        "solar_share_pct": summary.get("solar_share_pct", 0.0),
        "solar_generation_a": summary.get("solar_generation_a", 0.0),
        "bess_discharge_a": summary.get("bess_discharge_a", 0.0),
        "bess_soc_pct": summary.get("bess_soc_pct", 80.0),
        "net_base_load_a": summary.get("net_base_load_a", 0.0),
        "avg_soc_pct": summary.get("avg_soc_pct", 0.0),
        "ready_evs": summary.get("ready_evs", 0),
        "total_energy_kwh": summary.get("total_energy_kwh", 0.0),
        "exceedance_pct": summary.get("exceedance_pct", 0.0),
        "co2_avoided_kg": summary.get("co2_avoided_kg", 0.0),
        "co2_avoided_trees_eq": summary.get("co2_avoided_trees_eq", 0.0),
        "estimated_cost_saved_tl": summary.get("estimated_cost_saved_tl", 0.0),
        "managed_power_kw": summary.get("managed_power_kw", 0.0),
        "managed_total_a": summary.get("managed_total_a", 0.0),
        "base_load_a": summary.get("base_load_a", 0.0),
        "effective_feeder_limit_a": summary.get("effective_feeder_limit_a", 0.0),
        "v2g_total_a": round(snap.v2g_total_a, 2),
        "unmanaged_power_kw": summary.get("unmanaged_power_kw", 0.0),
        "headroom_a": round(max(0.0, core.load_balancer.effective_feeder_limit(core.transformer_temp_c, core.voltage_v) - core.base_load_a), 2),
        "phase_loads_a": summary.get("phase_loads_a", {"L1": 0.0, "L2": 0.0, "L3": 0.0}),
        "auto_bess_enabled": summary.get("auto_bess_enabled", False),
        "auto_thermal_enabled": summary.get("auto_thermal_enabled", False),
        "admin_override": snap.admin_override,
        "agent_apply_count": snap.agent_apply_count,
        "agent_insight_count": len(snap.agent_insights or []),
        "peak_shaved_a": round(core.peak_shaved_a, 2),
        "safety_margin_a": core.safety_margin_a,
        "phase_imbalance_a": summary.get("phase_imbalance_a", 0.0),
        "mqtt_connected": summary.get("mqtt_connected", False),
        "agent_mode": summary.get("agent_mode", "shadow"),
        "transformer_temp_c": summary.get("transformer_temp_c", 45.0),
        "voltage_v": summary.get("voltage_v", 400.0),
        "frequency_hz": round(50.0 - max(0.0, (400.0 - core.voltage_v) * 0.005), 2),
        "power_factor": 0.98,
    }


@router.get("/api/system/overview")
def get_system_overview(request: Request) -> dict:
    core = request.app.state.core
    return _overview_payload(request, core.run_control_cycle())


@router.get("/api/system/version")
def get_system_version() -> dict:
    """Build and runtime version info for diagnostics and deployment tracking."""
    import sys
    return {
        "version": APP_VERSION,
        "python": sys.version.split()[0],
        "environment": environment(),
    }


@router.get("/api/system/endpoints")
def get_system_endpoints() -> dict:
    return {
        "version": APP_VERSION,
        "architecture": "4-Tier IoT (Edge <-> MQTT v5 <-> FastAPI <-> Web UI)",
        "agent": "AI Ops Agent (rule-based, explainable, guardrailed)",
        "endpoints": [
            "/api/health",
            "/api/health/live",
            "/api/health/ready",
            "/api/summary",
            "/api/system/overview",
            "/api/system/version",
            "/api/system/endpoints",
            "/api/system/kpis",
            "/api/system/report",
            "/api/system/timeline",
            "/api/tariffs/epdk",
            "/api/solar/forecast",
            "/api/datasets",
            "/api/fleet/profiles",
            "/api/analytics/efficiency",
            "/api/benchmark",
            "/api/audit/verify",
            "/api/ai/model",
            "/api/ai/forecast",
            "/api/ai/plan",
            "/api/ai/apply",
            "/api/sites",
            "/api/evse/{evse_id}/ocpp201",
            "/api/evse/{evse_id}/ocpp201/boot-notification",
            "/api/evse/{evse_id}/ocpp201/heartbeat",
            "/api/evse/{evse_id}/ocpp201/status-notification",
            "/api/evse/{evse_id}/ocpp201/security-event",
            "/api/evse/{evse_id}/ocpp201/transaction-event",
            "/api/evse/{evse_id}/ocpp201/get-variables",
            "/api/evse/{evse_id}/ocpp201/set-variables",
            "/api/evse/{evse_id}/ocpp201/notify-report",
            "/api/export/csv",
            "/api/export/audit",
            "/api/export/ocpp",
            "/api/export/config",
            "/api/agent/status",
            "/api/agent/run",
            "/api/agent/apply",
            "/api/agent/autonomy",
            "/api/agent/cap",
            "/api/agent/override",
            "/api/agent/whatif",
            "/api/agent/ask",
            "/api/agent/dismiss",
            "/api/agent/memory",
            "/api/agent/log",
            "/api/agent/insights",
            "/api/agent/suggestions",
            "/api/agent/capabilities",
            "/api/system/backup",
            "/api/system/backups",
            "/api/system/backup/offsite",
            "/api/system/backup/s3",
            "/api/system/backup/sync",
            "/api/system/backups/sync",
            "/api/system/backup/upload",
            "/metrics",
        ],
    }


def _kpis_payload(snap: SystemSnapshot) -> dict:
    k = snap.kpis
    return {
        "version": APP_VERSION,
        "targets": {
            "exceedance_pct": "<= 0.0%",
            "throttle_latency_ms": "< 2000 ms",
            "off_peak_utilization_pct": "> 90%",
            "lwt_recovery_s": "< 6.0 s",
        },
        "measured": {
            "exceedance_pct": k.exceedance_pct,
            "exceedance_count": k.exceedance_count,
            "avg_throttle_latency_ms": k.avg_throttle_latency_ms,
            "last_throttle_latency_ms": k.last_throttle_latency_ms,
            "off_peak_utilization_pct": k.night_utilization_pct,
            "lwt_recovery_s": k.last_offline_recovery_s,
            "total_cycles": k.total_cycles,
        },
        "all_targets_met": k.exceedance_pct == 0.0 and k.avg_throttle_latency_ms < 2000.0,
    }


@router.get("/api/system/kpis")
def get_system_kpis(request: Request) -> dict:
    return _kpis_payload(request.app.state.core.run_control_cycle())


@router.get("/api/system/report")
def get_system_report(request: Request) -> JSONResponse:
    snap = request.app.state.core.run_control_cycle()
    report = {
        "version": APP_VERSION,
        "overview": _overview_payload(request, snap),
        "kpis": _kpis_payload(snap),
        "epdk_tariffs": get_epdk_tariffs(request),
        "solar_forecast": get_solar_forecast(request),
        "efficiency": _efficiency_payload(request.app.state.core, snap),
    }
    return JSONResponse(
        content=report,
        headers={"Content-Disposition": "attachment; filename=gridbalance_executive_report.json"},
    )


@router.get("/api/system/timeline")
def get_system_timeline(request: Request) -> dict:
    core = request.app.state.core
    ds_path = Path(__file__).resolve().parent.parent.parent / "data" / "istanbul_campus_dataset.json"
    samples: list[dict] = []
    try:
        data = json.loads(ds_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            raw = data.get("samples", [])
            if isinstance(raw, list):
                samples = [s for s in raw if isinstance(s, dict)]
    except (OSError, json.JSONDecodeError):
        samples = []
    rows = []
    budget_a = core.feeder_limit_a - core.safety_margin_a
    for s in samples:
        try:
            hour_int = int(str(s.get("hour", "12")).split(":")[0])
            base_a = float(s.get("base_load_a", 40.0))
            solar_a = float(s.get("solar_a", 0.0))
        except (TypeError, ValueError, AttributeError):
            continue
        tier = "off_peak" if (hour_int >= 22 or hour_int < 6) else ("peak" if 17 <= hour_int < 22 else "standard")
        rows.append(
            {
                "hour": s.get("hour"),
                "base_load_a": base_a,
                "solar_a": solar_a,
                "solar_kw": three_phase_kw(solar_a, core.voltage_v),
                "epdk_tier": tier,
                "rate_tl_per_kwh": core.tariff_rates.get(tier, 3.20),
                "recommended_ev_cap_a": round(max(6.0, min(96.0, budget_a - base_a + solar_a)), 1),
            }
        )
    return {"version": APP_VERSION, "count": len(rows), "timeline": rows}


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
        content={"version": APP_VERSION, "count": len(core.ocpp_log), "logs": core.ocpp_log[:100]},
        headers={"Content-Disposition": "attachment; filename=gridbalance_ocpp_logs.json"},
    )


@router.get("/api/export/config")
def export_config(request: Request) -> JSONResponse:
    cfg = get_config(request)
    cfg.update({"version": APP_VERSION, "epdk_co2_factor_kg_per_kwh": 0.42})
    return JSONResponse(
        content=cfg,
        headers={"Content-Disposition": "attachment; filename=gridbalance_config.json"},
    )


@router.post("/api/system/backup", dependencies=[Depends(require_admin)])
def create_backup(request: Request) -> dict:
    """Create an on-demand verified backup in GRIDBALANCE_BACKUP_DIR."""
    directory = backup_directory()
    if not directory:
        raise HTTPException(
            status_code=400,
            detail="GRIDBALANCE_BACKUP_DIR is not configured; set it to enable backups.",
        )
    core = request.app.state.core
    try:
        result = scheduled_backup(
            directory,
            db_path=getattr(core.db, "db_path", None),
            database_url=core.db.database_url,
            compress=backup_compressed(),
            keep=backup_keep(),
        )
    except Exception as exc:  # noqa: BLE001 - surface a clean 500 to the operator
        raise HTTPException(status_code=500, detail=f"Backup failed: {exc}") from exc
    core.add_alert(
        "info",
        "backup",
        f"On-demand database backup written ({result['bytes']} bytes).",
        operator=get_operator(request),
    )
    return {
        "status": "created",
        "engine": result["engine"],
        "destination": result["destination"],
        "bytes": result["bytes"],
        "compressed": result["compressed"],
        "integrity": result["integrity"],
        "removed": result["removed"],
    }


@router.get("/api/system/backups", dependencies=[Depends(require_admin)])
def list_backups() -> dict:
    """List retained automatic backups (newest first)."""
    directory = backup_directory()
    if not directory:
        return {"configured": False, "directory": None, "backups": []}
    folder = Path(directory)
    files = sorted(
        (p for p in folder.glob(f"{BACKUP_PREFIX}*") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return {
        "configured": True,
        "directory": directory,
        "keep": backup_keep(),
        "backups": [
            {
                "name": p.name,
                "bytes": p.stat().st_size,
                "modified": p.stat().st_mtime,
            }
            for p in files
        ],
    }


@router.post("/api/system/backup/offsite", dependencies=[Depends(require_admin)])
def create_offsite_backup(request: Request) -> dict:
    """Create a verified local backup and upload it to the configured S3 bucket."""
    directory = backup_directory()
    if not directory:
        raise HTTPException(
            status_code=400,
            detail="GRIDBALANCE_BACKUP_DIR is not configured; set it to enable backups.",
        )
    if not backup_offsite_enabled():
        raise HTTPException(
            status_code=400,
            detail="GRIDBALANCE_BACKUP_S3_BUCKET is not configured; set it to enable offsite backups.",
        )
    core = request.app.state.core
    try:
        result = offsite_backup(
            directory,
            db_path=getattr(core.db, "db_path", None),
            database_url=core.db.database_url,
            compress=backup_compressed(),
            keep=backup_keep(),
        )
    except Exception as exc:  # noqa: BLE001 - surface a clean 500 to the operator
        raise HTTPException(status_code=500, detail=f"Offsite backup failed: {exc}") from exc
    core.add_alert(
        "info",
        "backup",
        f"Offsite database backup uploaded ({result['offsite']['bytes']} bytes).",
        operator=get_operator(request),
    )
    return {
        "status": result.get("status", "created+uploaded"),
        "engine": result["engine"],
        "destination": result["destination"],
        "bytes": result["bytes"],
        "compressed": result["compressed"],
        "integrity": result["integrity"],
        "removed": result["removed"],
        "offsite": result.get("offsite"),
    }


# Aliases for compatibility with alternate client spellings.
@router.post("/api/system/backup/s3", dependencies=[Depends(require_admin)])
def create_s3_backup(request: Request) -> dict:
    return create_offsite_backup(request)


@router.post("/api/system/backups/sync", dependencies=[Depends(require_admin)])
def sync_backups(request: Request) -> dict:
    return create_offsite_backup(request)


@router.post("/api/system/backup/sync", dependencies=[Depends(require_admin)])
def sync_backup(request: Request) -> dict:
    return create_offsite_backup(request)


@router.post("/api/system/backup/upload", dependencies=[Depends(require_admin)])
def upload_latest_backup(request: Request) -> dict:
    """Upload the newest retained local backup to the configured bucket."""
    directory = backup_directory()
    if not directory:
        raise HTTPException(status_code=400, detail="GRIDBALANCE_BACKUP_DIR is not configured.")
    if not backup_offsite_enabled():
        raise HTTPException(status_code=400, detail="GRIDBALANCE_BACKUP_S3_BUCKET is not configured.")
    folder = Path(directory)
    files = sorted(
        (p for p in folder.glob(f"{BACKUP_PREFIX}*") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not files:
        raise HTTPException(status_code=404, detail="No local backups to upload.")
    try:
        result = upload_backup(files[0])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Offsite upload failed: {exc}") from exc
    return {"status": "uploaded", "offsite": result}


@router.delete("/api/alerts", dependencies=[Depends(require_admin)])
def clear_alerts(request: Request) -> dict:
    request.app.state.core.alerts.clear()
    return {"status": "cleared"}


@router.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics(request: Request) -> str:
    return request.app.state.core.format_prometheus_metrics()
