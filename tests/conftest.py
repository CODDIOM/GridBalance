"""Isolate the test suite from the local demo database.

Without this, modules that import the shared FastAPI ``app`` open ``gridbalance.db`` and
append test alerts/sessions to the demo file (or race a running demo). The in-memory
database keeps every test run side-effect free.
"""

from __future__ import annotations

import os

os.environ.setdefault("GRIDBALANCE_DB_PATH", ":memory:")
