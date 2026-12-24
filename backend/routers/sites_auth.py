"""Authentication, schema migration listing, and multi-site substation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.auth import issue_auth_token, resolve_role_for_key, verify_auth_token
from backend.routers.security import enforce_rate_limit, get_operator, require_admin, require_api_key
from shared.config import GRID_CONFIG

router = APIRouter()

class AuthLoginRequest(BaseModel):
    username: str = Field(default="operator", min_length=2, max_length=48)
    api_key: str = ""

class SiteRegisterRequest(BaseModel):
    site_id: str = Field(min_length=2, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=2, max_length=80)
    feeder_limit_a: float = Field(default=100.0, ge=32.0, le=1000.0)
    safety_margin_a: float = Field(default=1.0, ge=0.5, le=20.0)

@router.post("/api/auth/login")
def auth_login(request: Request, req: AuthLoginRequest) -> dict:
    """Issue a signed HS256 bearer token with resolved RBAC role."""
    enforce_rate_limit(request)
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

@router.get("/api/schema/migrations")
def get_schema_migrations(request: Request) -> dict:
    """List tracked database schema migrations."""
    rows = request.app.state.core.db.list_migrations()
    return {"count": len(rows), "migrations": rows}

@router.get("/api/sites")
def list_sites(request: Request) -> list[dict]:
    core = request.app.state.core
    snap = core.run_control_cycle()
    active_evses = sum(1 for e in snap.evses if bool(e.connected_vehicle))
    registered = core.db.list_sites()
    result: list[dict] = []
    for row in registered:
        is_active = row["site_id"] == core.active_site_id
        result.append(
            {
                "site_id": row["site_id"],
                "name": row["name"],
                "feeder_limit_a": row["feeder_limit_a"],
                "effective_feeder_limit_a": snap.effective_feeder_limit_a if is_active else row["feeder_limit_a"],
                "safety_margin_a": row["safety_margin_a"],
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
    core.activate_site(site_id, round(max(32.0, min(1000.0, site["feeder_limit_a"])), 1), round(max(0.5, min(20.0, site["safety_margin_a"])), 1))
    core.add_alert(
        "info",
        "sites",
        f"Switched active substation to '{site_id}' ({site['feeder_limit_a']:.1f} A).",
        operator=get_operator(request),
    )
    core.run_control_cycle()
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
