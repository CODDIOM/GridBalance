"""Schema migration inspection and rollback endpoints (admin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.routers.security import require_admin

router = APIRouter()


class RollbackRequest(BaseModel):
    version: int | None = None
    name: str | None = None
    steps: int = 1


@router.post("/api/schema/rollback", dependencies=[Depends(require_admin)])
def rollback_migrations(req: RollbackRequest, request: Request) -> dict:
    db = request.app.state.core.db
    try:
        if req.version is not None:
            rows = db.rollback_to_version(req.version)
        else:
            rows = db.rollback_migration(version=None, name=req.name, steps=req.steps)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Rollback failed: {exc}") from exc
    return {"count": len(rows), "migrations": rows}
