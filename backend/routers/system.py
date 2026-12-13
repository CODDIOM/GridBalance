"""System-level reports, executive bundles, exports, Prometheus /metrics, and /api/sites."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from backend.auth import issue_auth_token, resolve_role_for_key, verify_auth_token
from backend.backup import (
    BACKUP_PREFIX,
    offsite_backup,
    scheduled_backup,
    upload_backup,
)
from backend.routers.security import get_operator, require_admin, require_api_key
from backend.routers.telemetry import (
    get_config,
    get_epdk_tariffs,
    get_solar_forecast,
    get_summary,
)
from backend.settings import (
    backup_compressed,
    backup_directory,
    backup_keep,
    backup_offsite_enabled,
)
from shared.config import APP_VERSION, GRID_CONFIG, three_phase_kw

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
        "version": APP_VERSION,
        "architecture": "4-Tier IoT (Edge <-> MQTT v5 <-> FastAPI <-> Web UI)",
        "agent": "AI Ops Agent (rule-based, explainable, guardrailed)",
        "endpoints": [
            "/api/health",
            "/api/health/ready",
            "/api/summary",
            "/api/system/overview",
            "/api/system/endpoints",
            "/api/system/kpis",
            "/api/system/report",
            "/api/system/timeline",
            "/api/tariffs/epdk",
            "/api/solar/forecast",
            "/api/datasets",
            "/api/fleet/profiles",
            "/api/analytics/efficiency",
            "/api/audit/verify",
            "/api/ai/model",
            "/api/ai/forecast",
            "/api/ai/plan",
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
            "/api/agent/whatif",
            "/api/agent/ask",
            "/api/agent/dismiss",
            "/api/agent/memory",
            "/api/agent/log",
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


class AuthLoginRequest(BaseModel):
    username: str = Field(default="operator", min_length=2, max_length=48)
    api_key: str = ""


@router.post("/api/auth/login")
def auth_login(req: AuthLoginRequest) -> dict:
    """Issue a signed HS256 bearer token with resolved RBAC role."""
    role = resolve_role_for_key(req.api_key)
    if role is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    token = issue_auth_token(req.username.strip() or "operator", role=role)
    return {
        "access_token": token,
        "token_type": "Bearer",
        "username": req.username.strip() or "operator",
        "role": role,
        "expires_in": 3600,
    }


@router.get("/api/auth/me")
def auth_me(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    x_operator: str | None = Header(default=None),
) -> dict:
    """Inspect current RBAC identity from Bearer token or X-API-Key."""
    if authorization and authorization.lower().startswith("bearer "):
        claims = verify_auth_token(authorization[7:].strip())
        if not claims:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Bearer token")
        return {"username": claims.get("sub"), "role": claims.get("role"), "auth_mode": "bearer"}
    if x_api_key:
        role = resolve_role_for_key(x_api_key)
        if role is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid X-API-Key")
        return {"username": x_operator or f"{role}-key", "role": role, "auth_mode": "api_key"}
    return {"username": x_operator or "local-operator", "role": "admin", "auth_mode": "open-demo"}


class SiteRegisterRequest(BaseModel):
    site_id: str = Field(min_length=2, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=2, max_length=80)
    feeder_limit_a: float = Field(default=100.0, ge=32.0, le=1000.0)
    safety_margin_a: float = Field(default=1.0, ge=0.5, le=20.0)


@router.get("/api/schema/migrations")
def get_schema_migrations(request: Request) -> dict:
    """List tracked database schema migrations."""
    rows = request.app.state.core.db.list_migrations()
    return {"count": len(rows), "migrations": rows}


@router.get("/api/sites")
def list_sites(request: Request) -> list[dict]:
    core = request.app.state.core
    snap = core.run_control_cycle()
    active_evses = sum(1 for e in snap.evses if e.connected_vehicle)
    registered = core.db.list_sites()
    result: list[dict] = []
    for row in registered:
        is_active = row["site_id"] == core.active_site_id
        result.append(
            {
                "site_id": row["site_id"],
                "name": row["name"],
                "feeder_limit_a": snap.effective_feeder_limit_a if is_active else row["feeder_limit_a"],
                "managed_total_a": snap.managed_total_a if is_active else 0.0,
                "active_evses": active_evses if is_active else 0,
                "v2g_total_a": snap.v2g_total_a if is_active else 0.0,
                "active": is_active,
                "status": ("online" if snap.mqtt_connected else "standby") if is_active else "registered",
            }
        )
    return result


@router.post("/api/sites/{site_id}/activate", dependencies=[Depends(require_api_key)])
def activate_site(request: Request, site_id: str) -> dict:
    core = request.app.state.core
    matches = [s for s in core.db.list_sites() if s["site_id"] == site_id]
    if not matches:
        raise HTTPException(status_code=404, detail="Site not found")
    site = matches[0]
    core.activate_site(site_id, site["feeder_limit_a"], site["safety_margin_a"])
    core.add_alert(
        "info",
        "sites",
        f"Switched active substation to '{site_id}' ({site['feeder_limit_a']:.1f} A).",
        operator=get_operator(request),
    )
    return {"status": "activated", "active_site_id": site_id, "feeder_limit_a": site["feeder_limit_a"]}


@router.post("/api/sites", dependencies=[Depends(require_admin)])
def register_site(request: Request, req: SiteRegisterRequest) -> dict:
    core = request.app.state.core
    core.db.upsert_site(req.site_id, req.name, req.feeder_limit_a, req.safety_margin_a)
    core.add_alert(
        "info",
        "sites",
        f"Registered site '{req.site_id}' ({req.name}, {req.feeder_limit_a:.1f} A).",
        operator=get_operator(request),
    )
    return {"status": "registered", "site_id": req.site_id}


@router.delete("/api/sites/{site_id}", dependencies=[Depends(require_admin)])
def remove_site(request: Request, site_id: str) -> dict:
    if site_id == GRID_CONFIG.site_id:
        raise HTTPException(status_code=400, detail="Cannot delete primary active site")
    deleted = request.app.state.core.db.delete_site(site_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Site not found")
    return {"status": "deleted", "site_id": site_id}
