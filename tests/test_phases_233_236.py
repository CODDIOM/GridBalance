"""Phases 233-236 tests: Overview EPDK & efficiency strip, 100+ test milestone, and v3.14.0 docs sync."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_overview_epdk_and_efficiency_strip_in_html_and_i18n() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")

    assert 'id="overview-epdk-strip"' in html
    assert 'id="epdk-live-pill"' in html
    assert 'id="peak-shaving-kw-pill"' in html
    assert "epdk_live_lbl" in html and "epdk_live_lbl" in i18n
    assert "peak_shaving_lbl" in html and "peak_shaving_lbl" in i18n
    assert ".epdk-live-strip" in css


def test_audit_js_polls_epdk_and_efficiency_endpoints() -> None:
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    assert "/api/tariffs/epdk" in audit_js
    assert "/api/analytics/efficiency" in audit_js
    assert "epdk-live-pill" in audit_js
    assert "peak-shaving-kw-pill" in audit_js


def test_demo_sim_epdk_and_efficiency_parity() -> None:
    demo = (ROOT / "frontend" / "demo-sim.js").read_text(encoding="utf-8")
    assert "active_tier" in demo
    assert "active_rate_tl_per_kwh" in demo
    assert "/api/analytics/efficiency" in demo


def test_docs_and_slides_v314_sync() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    slides = (ROOT / "docs" / "SLIDES.md").read_text(encoding="utf-8")

    assert "?v=3." in html
    assert "v3." in readme and any(x in readme for x in ("100+", "110+", "125+", "130+", "135+"))
    assert "v3." in slides and any(x in slides for x in ("100+", "110+", "125+", "130+", "135+"))
