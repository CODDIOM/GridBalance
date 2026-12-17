"""Tests for Phases 177-181: EPDK 3-Time ToU hour schedule, dataset detail endpoint, and real EV capacities."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_epdk_tou_hours_and_dataset_detail() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        core.dataset_hour = "02:00"
        assert core._tou_tariff()[0] == "off_peak"

        core.dataset_hour = "12:00"
        assert core._tou_tariff()[0] == "standard"

        core.dataset_hour = "18:00"
        assert core._tou_tariff()[0] == "peak"

        client = TestClient(app)
        ds = client.get("/api/datasets/uci_kaggle_24h").json()
        assert ds["dataset_id"] == "uci_kaggle_24h"
        assert ds["co2_factor_kg_per_kwh"] == 0.42
        assert len(ds["samples"]) == 12
    finally:
        app.state.core = prev_core


def test_phases_177_181_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8") + (root / "frontend" / "evse-cards.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    readme = (root / "README.md").read_text(encoding="utf-8")

    assert "?v=3." in html
    assert "88.5" in app_js
    assert "60.4" in app_js
    assert "datasetHour" in demo_js
    assert "v3." in readme
