"""Database restore endpoints (admin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.backup import restore_database
from backend.routers.security import require_admin

router = APIRouter()


class RestoreRequest(BaseModel):
    backup: str = Field(min_length=1)
    target: str | None = None


@router.post("/api/system/restore", dependencies=[Depends(require_admin)])
def restore_endpoint(req: RestoreRequest, request: Request) -> dict:
    core = request.app.state.core
    try:
        result = restore_database(req.backup, target=req.target, db_path=getattr(core.db, "db_path", None), database_url=core.db.database_url)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Restore failed: {exc}") from exc
    return result
