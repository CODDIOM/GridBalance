"""Leader election for multi-replica GridBalance-IoT deployments.

Only the elected leader runs the 2 s control loop, the MQTT client and the
scheduled maintenance tasks; followers serve the (read-only) REST API. The lease
is stored in the shared database when available and falls back to a
best-effort filesystem lock for single-host deployments.
"""

from __future__ import annotations

import fcntl
import os
from typing import Any

from backend import settings


def leader_election_enabled() -> bool:
    return settings.leader_election_enabled()


def leader_lease_seconds() -> int:
    return settings.leader_lease_seconds()


def leader_instance_id() -> str:
    return settings.leader_instance_id()


def leader_lock_path() -> str:
    return settings.leader_lock_path()


def _unwrap_db(db: Any) -> Any:
    if db is None:
        return None
    if hasattr(db, "acquire_leader_lease"):
        return db
    if hasattr(db, "db"):
        return _unwrap_db(db.db)
    if hasattr(db, "_conn"):
        return db
    return db


class LeaderElection:
    """Stateful leader-election helper around a shared lease store."""

    def __init__(
        self,
        db: Any = None,
        *,
        instance_id: str | None = None,
        lease_seconds: int | None = None,
        name: str = "gridbalance-control",
        lock_path: str | None = None,
    ) -> None:
        self.db = _unwrap_db(db)
        self.instance_id = instance_id or leader_instance_id()
        self.lease_seconds = lease_seconds or leader_lease_seconds()
        self.name = name
        self.lock_path = lock_path or leader_lock_path()
        self._is_leader = False
        self._lock_file: Any = None

    # -- public API ---------------------------------------------------------
    def try_acquire(self) -> bool:
        if not leader_election_enabled():
            self._is_leader = True
            return True
        if self.db is not None and hasattr(self.db, "acquire_leader_lease"):
            try:
                ok = bool(self.db.acquire_leader_lease(self.name, self.instance_id, self.lease_seconds))
            except Exception:  # noqa: BLE001 - never crash the app on lease errors
                ok = self._file_acquire()
        else:
            ok = self._file_acquire()
        self._is_leader = ok
        return ok

    acquire = try_acquire
    acquire_leader = try_acquire
    try_acquire_leader = try_acquire

    def is_leader(self) -> bool:
        if not leader_election_enabled():
            return True
        if self._is_leader:
            # verify lease still valid when a db is available
            if self.db is not None and hasattr(self.db, "get_leader"):
                try:
                    current = self.db.get_leader(self.name)
                    if current is not None and current != self.instance_id:
                        self._is_leader = False
                except Exception:  # noqa: BLE001
                    pass
        return self._is_leader

    def heartbeat(self) -> bool:
        if not leader_election_enabled():
            return True
        if self.db is not None and hasattr(self.db, "renew_leader_lease"):
            try:
                ok = bool(self.db.renew_leader_lease(self.name, self.instance_id, self.lease_seconds))
                self._is_leader = ok
                return ok
            except Exception:  # noqa: BLE001
                pass
        # file lock stays valid while process holds it
        return self._is_leader

    renew = heartbeat
    renew_lease = heartbeat

    def release(self) -> bool:
        if self.db is not None and hasattr(self.db, "release_leader_lease"):
            try:
                self.db.release_leader_lease(self.name, self.instance_id)
            except Exception:  # noqa: BLE001
                pass
        self._file_release()
        self._is_leader = False
        return True

    step_down = release
    release_leader = release

    def status(self) -> dict[str, Any]:
        current = None
        expired = True
        if self.db is not None and hasattr(self.db, "get_leader"):
            try:
                current = self.db.get_leader(self.name)
                expired = self.db.leader_lease_expired(self.name)
            except Exception:  # noqa: BLE001
                pass
        return {
            "enabled": leader_election_enabled(),
            "name": self.name,
            "instance_id": self.instance_id,
            "is_leader": self.is_leader(),
            "current_leader": current,
            "lease_seconds": self.lease_seconds,
            "expired": expired,
        }

    # -- file fallback -------------------------------------------------------
    def _file_acquire(self) -> bool:
        try:
            fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        except OSError:
            return False
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, OSError):
            os.close(fd)
            return False
        self._lock_file = fd
        try:
            os.ftruncate(fd, 0)
            os.write(fd, self.instance_id.encode("utf-8"))
        except OSError:
            pass
        return True

    def _file_release(self) -> None:
        if self._lock_file is not None:
            try:
                fcntl.flock(self._lock_file, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(self._lock_file)
            except OSError:
                pass
            self._lock_file = None

    def __enter__(self) -> "LeaderElection":
        self.try_acquire()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.release()


# -- module-level helpers ----------------------------------------------------
def acquire_leader(
    db: Any = None,
    instance_id: str | None = None,
    lease_seconds: int | None = None,
    name: str = "gridbalance-control",
) -> bool:
    election = LeaderElection(db, instance_id=instance_id, lease_seconds=lease_seconds, name=name)
    return election.try_acquire()


def try_acquire_leader(*args: Any, **kwargs: Any) -> bool:
    return acquire_leader(*args, **kwargs)


def is_leader(
    db: Any = None,
    instance_id: str | None = None,
    name: str = "gridbalance-control",
) -> bool:
    if not leader_election_enabled():
        return True
    inst = instance_id or leader_instance_id()
    dbi = _unwrap_db(db)
    if dbi is not None and hasattr(dbi, "get_leader"):
        try:
            current = dbi.get_leader(name)
            return current == inst
        except Exception:  # noqa: BLE001
            pass
    return False


def release_leader(
    db: Any = None,
    instance_id: str | None = None,
    name: str = "gridbalance-control",
) -> bool:
    dbi = _unwrap_db(db)
    inst = instance_id or leader_instance_id()
    if dbi is not None and hasattr(dbi, "release_leader_lease"):
        try:
            dbi.release_leader_lease(name, inst)
        except Exception:  # noqa: BLE001
            pass
    return True


def get_leader(db: Any = None, name: str = "gridbalance-control") -> str | None:
    dbi = _unwrap_db(db)
    if dbi is not None and hasattr(dbi, "get_leader"):
        try:
            return dbi.get_leader(name)
        except Exception:  # noqa: BLE001
            return None
    return None


def leader_status(db: Any = None, instance_id: str | None = None) -> dict[str, Any]:
    election = LeaderElection(db, instance_id=instance_id)
    return election.status()


# backwards-friendly names
LeaderLock = LeaderElection
LeaderLease = LeaderElection
LeaderElector = LeaderElection
election = acquire_leader
acquire = acquire_leader
release = release_leader
status = leader_status
"""Module-level convenience aliases for common call styles."""


def create_leader_election(*args: Any, **kwargs: Any) -> LeaderElection:
    return LeaderElection(*args, **kwargs)
"""Factory alias."""


# Alias modules will import this module's attributes.
__all__ = [
    "LeaderElection",
    "LeaderLock",
    "LeaderLease",
    "LeaderElector",
    "leader_election_enabled",
    "leader_lease_seconds",
    "leader_instance_id",
    "leader_lock_path",
    "acquire_leader",
    "try_acquire_leader",
    "is_leader",
    "release_leader",
    "get_leader",
    "leader_status",
]
