"""Tests for Phases 138-141: Auto Thermal UI/demo parity, cache-busting, JS syntax, and docs sync."""

import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app


def test_auto_thermal_snapshot_and_ui_parity() -> None:
    prev_core = app.state.core
    core = ControlCoreState(db_path=":memory:")
    app.state.core = core
    try:
        client = TestClient(app)
        res = client.post("/api/derating/auto?enabled=true")
        assert res.status_code == 200
        assert res.json()["auto_thermal_enabled"] is True

        snap = client.get("/api/snapshot").json()
        assert snap["auto_thermal_enabled"] is True
    finally:
        app.state.core = prev_core

    root = Path(__file__).resolve().parent.parent
    html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    demo_js = (root / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    i18n_js = (root / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert "btn-auto-thermal" in html
    assert "?v=2.4.0" in html or "?v=2.5.0" in html or "?v=2.6.0" in html or "?v=2.7.0" in html or "?v=2.8.0" in html
    assert "?v=2.3.2" not in html
    assert "toggleAutoThermal" in app_js
    assert "auto_thermal_enabled" in demo_js
    assert "/api/derating/auto" in demo_js
    assert "btn_auto_thermal" in i18n_js


def test_frontend_js_syntax_and_docs_sync() -> None:
    root = Path(__file__).resolve().parent.parent
    node_bin = shutil.which("node")
    if node_bin:
        for js_file in sorted((root / "frontend").glob("*.js")):
            proc = subprocess.run([node_bin, "--check", str(js_file)], capture_output=True, text=True)
            assert proc.returncode == 0, f"Syntax error in {js_file.name}: {proc.stderr}"

    readme = (root / "README.md").read_text(encoding="utf-8")
    slides = (root / "docs" / "SLIDES.md").read_text(encoding="utf-8")
    report = (root / "docs" / "FINAL_REPORT.md").read_text(encoding="utf-8")
    assert "v2.4.0" in readme or "v2.5.0" in readme or "v2.8.0" in readme
    assert "v2.4.0" in slides
    assert "v2.4.0" in report
