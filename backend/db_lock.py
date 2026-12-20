"""Run public database store methods one at a time on the shared connection.

FastAPI serves synchronous endpoints from a thread pool, so several request threads can call
the same ``TelemetryDatabase`` at once. SQLite rejects concurrent use of one connection
(``InterfaceError`` / ``OperationalError``), which surfaced as HTTP 500 on the dashboard.
Every public store method now takes the instance RLock; private helpers run inside it.
"""

from __future__ import annotations

import functools
import types
from collections.abc import Callable
from typing import Any


def locked_method(fn: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(fn)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return fn(self, *args, **kwargs)

    wrapper.__db_locked__ = True  # type: ignore[attr-defined]
    return wrapper


def lock_store_methods(cls: type) -> None:
    """Wrap every public method along ``cls``'s MRO once, so inherited mixins are covered."""
    for base in reversed(cls.__mro__):
        for name, attr in list(vars(base).items()):
            if (
                isinstance(attr, types.FunctionType)
                and not name.startswith("_")
                and not getattr(attr, "__db_locked__", False)
            ):
                setattr(base, name, locked_method(attr))
