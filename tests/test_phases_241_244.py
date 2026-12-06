"""Phases 241-244 tests: scrubber hour presets, demo script, and v3.16.0 parity."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_scrubber_presets_and_demo_script_v316() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    demo_script = (ROOT / "docs" / "DEMO_SCRIPT.md").read_text(encoding="utf-8")

    assert "jumpDatasetHour(3)" in html
    assert "jumpDatasetHour(12)" in html
    assert "jumpDatasetHour(19)" in html
    assert "?v=3.16.0" in html
    assert ".scrubber-presets" in css
    assert "jumpDatasetHour" in audit_js
    assert "btn_scrubber_night" in i18n
    assert "btn_scrubber_solar" in i18n
    assert "btn_scrubber_peak" in i18n
    assert "v3.16.0" in demo_script
