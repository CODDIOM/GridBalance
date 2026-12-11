"""Logging configuration for production observability.

Development keeps the readable one-line format. Setting ``GRIDBALANCE_LOG_JSON=1`` switches
the root handler to JSON lines, which is what log shippers (Loki, CloudWatch, Datadog) expect.
Request middleware adds ``request_id``, ``method``, ``path``, ``status``, ``duration_ms`` and
``client`` as structured extras on the access record.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone

_LOG_EXTRA_FIELDS = ("request_id", "method", "path", "status", "duration_ms", "client")


class JsonFormatter(logging.Formatter):
    """Render a log record as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in _LOG_EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def json_logs_enabled() -> bool:
    return os.getenv("GRIDBALANCE_LOG_JSON", "").strip().lower() in {"1", "true", "yes"}


def configure_logging(level: int = logging.INFO) -> None:
    """Install a single root handler (JSON in production mode, readable otherwise)."""
    handler = logging.StreamHandler(sys.stdout)
    if json_logs_enabled():
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
