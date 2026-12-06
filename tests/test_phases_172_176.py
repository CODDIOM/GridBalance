"""Tests for Phases 172-176: real UCI/Kaggle 24h dataset, /api/datasets, dataset_hour, and v3.1.0 parity."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_real_datasets_preset_and_dataset_hour() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)

        ds_list = client.get("/api/datasets").json()
        assert ds_list["co2_factor_kg_per_kwh"] == 0.42
        ids = [d["id"] for d in ds_list["datasets"]]
        assert "istanbul_campus" in ids
        assert "uci_kaggle_24h" in ids

        res = client.post("/api/dataset/preset?name=uci_kaggle_24h")
        assert res.status_code == 200
        data = res.json()
        assert data["dataset"] == "uci_kaggle_24h"
        assert data["count"] == 12

        snap = client.get("/api/snapshot").json()
        assert snap["active_scenario"] == "real_data_replay"
        assert snap["dataset_hour"] is not None
    finally:
        app.state.core = prev_core


def test_phases_172_176_ui_and_demo_parity() -> None:
    root = Path(__file__).resolve().parent.parent
    uci_path = root / "data" / "uci_kaggle_24h.json"
    assert uci_path.exists()

    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    audit_js = (root / "frontend" / "audit.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "uci_kaggle_24h" in html
    assert "?v=3.1.0" in html or "?v=3.2.0" in html
    assert "dataset_hour" in app_js
    assert "loadPresetDataset" in audit_js
    assert "UCI_KAGGLE_DATASET" in demo_js
    assert "/api/dataset/preset" in demo_js
    assert "dataset_hour" in demo_js
    assert "btn_uci_data" in i18n_js
