"""Leader-election REST surface for multi-replica deployments."""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.leader_election import acquire_leader, get_leader, release_leader
from backend.settings import leader_election_enabled, leader_instance_id, leader_lease_seconds

router = APIRouter()


@router.get("/api/leader")
@router.get("/api/system/leader")
@router.get("/api/leadership")
@router.get("/api/leader/status")
def get_leader_status(request: Request) -> dict:
    current = get_leader(request.app.state.core.db)
    return {
        "enabled": leader_election_enabled(),
        "status": "leader" if getattr(request.app.state, "is_leader", True) else "follower",
        "is_leader": bool(getattr(request.app.state, "is_leader", True)),
        "instance_id": leader_instance_id(),
        "leader_instance_id": current,
        "current_leader": current,
        "leader": current,
        "lease_seconds": leader_lease_seconds(),
        "leader_elected": current is not None,
    }


@router.post("/api/leader/acquire")
@router.post("/api/system/leader/acquire")
def acquire_leader_endpoint(request: Request) -> dict:
    core = request.app.state.core
    ok = acquire_leader(core.db, leader_instance_id(), leader_lease_seconds())
    request.app.state.is_leader = ok
    core.is_leader = ok
    return {"status": "acquired" if ok else "denied", "is_leader": ok}


@router.post("/api/leader/release")
@router.post("/api/system/leader/release")
def release_leader_endpoint(request: Request) -> dict:
    core = request.app.state.core
    release_leader(core.db, leader_instance_id())
    request.app.state.is_leader = False
    core.is_leader = False
    return {"status": "released", "is_leader": False}
