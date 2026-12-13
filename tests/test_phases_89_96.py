"""Tests for Phases 89-96: SessionManager, extreme overload resilience, demo parity, and modularity."""

from __future__ import annotations

from pathlib import Path

from backend.database import TelemetryDatabase
from backend.load_balancer import LoadBalancer
from backend.session_manager import SessionManager
from shared.models import AllocationMode, EVSEStatus, EVSETelemetry

ROOT = Path(__file__).resolve().parent.parent


def test_session_manager_lifecycle():
    db = TelemetryDatabase(":memory:")
    sm = SessionManager(db)
    evse = EVSETelemetry(
        evse_id="evse-1",
        status=EVSEStatus.CHARGING,
        current_a=16.0,
        power_kw=11.09,
        soc_pct=40.0,
        allocated_limit_a=16.0,
        connected_vehicle=True,
    )

    sm.update(evse, new_limit=16.0, changed=True, tariff_rate_tl=3.20)
    assert "evse-1" in sm.active_sessions
    assert sm.active_sessions["evse-1"]["throttle_events"] == 1
    assert sm.active_sessions["evse-1"]["energy_kwh"] > 0.0
    assert sm.active_sessions["evse-1"]["cost_tl"] > 0.0

    # Unplug -> archives session as completed
    evse.connected_vehicle = False
    evse.status = EVSEStatus.IDLE
    sm.update(evse, new_limit=0.0, changed=True, tariff_rate_tl=3.20)
    assert "evse-1" not in sm.active_sessions
    rows = db.list_sessions(evse_id="evse-1", status="completed")
    assert len(rows) == 1
    assert rows[0]["status"] == "completed"
    db.close()


def test_extreme_overload_pauses_all_evs_safely():
    lb = LoadBalancer()
    evses = [
        EVSETelemetry(
            evse_id=f"evse-{i}",
            status=EVSEStatus.CHARGING,
            current_a=0.0,
            power_kw=0.0,
            soc_pct=20.0 * i,
            allocated_limit_a=32.0,
            connected_vehicle=True,
        )
        for i in range(1, 4)
    ]
    # 95 A base load -> headroom = 4 A < 6 A IEC floor -> all 3 EVs paused
    res = lb.compute_allocations(base_load_a=95.0, evses=evses, mode=AllocationMode.EQUAL)
    assert res.managed_ev_load_a == 0.0
    assert len(res.paused_ids) == 3


def test_demo_sim_and_ui_billing_parity():
    demo_js = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    index_html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "/api/billing" in demo_js
    assert 'endsWith("/reset")' in demo_js
    assert 'id="bill-energy"' in index_html
    assert 'id="bill-cost"' in index_html
    assert 'id="bill-saved"' in index_html
    i18n_js = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    assert "bill_energy_lbl" in i18n_js
    assert "bill_cost_lbl" in i18n_js
    assert "bill_saved_lbl" in i18n_js


def test_codebase_modularity_under_500_lines():
    for folder in ("backend", "frontend", "simulators"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in {".py", ".js", ".html"} and path.is_file():
                line_count = len(path.read_text(encoding="utf-8").splitlines())
                assert line_count <= 500, f"{path.relative_to(ROOT)} has {line_count} lines (> 500)"


def test_list_sessions_survives_legacy_rows_with_missing_numbers(tmp_path):
    """An older database can hold NULL metrics; listing it must not raise TypeError."""
    import sqlite3

    db_path = tmp_path / "legacy.db"
    raw = sqlite3.connect(db_path)
    raw.execute(
        """
        CREATE TABLE charging_sessions (
            session_id TEXT PRIMARY KEY,
            evse_id TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            energy_kwh REAL,
            cost_tl REAL,
            peak_current_a REAL,
            throttle_events INTEGER NOT NULL,
            status TEXT NOT NULL
        )
        """
    )
    raw.execute(
        "INSERT INTO charging_sessions VALUES ('legacy', 'evse-1', '2026-01-01T00:00:00Z', NULL, NULL, NULL, NULL, 0, 'active')"
    )
    raw.commit()
    raw.close()

    db = TelemetryDatabase(str(db_path))
    rows = db.list_sessions(limit=5)
    assert len(rows) == 1
    assert rows[0]["energy_kwh"] is None
    assert rows[0]["cost_tl"] is None
    assert rows[0]["peak_current_a"] is None
    db.close()
