"""Phases 281-284 tests: animated 3-phase bars, Copy JSON modal button, and v3.25.0 release sync."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_phase_bars_and_copy_modal_v325() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    app_js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    slides = (ROOT / "docs" / "SLIDES.md").read_text(encoding="utf-8")

    assert 'id="phase-l1-bar"' in html
    assert 'id="phase-l2-bar"' in html
    assert 'id="phase-l3-bar"' in html
    assert 'id="btn-copy-modal-json"' in html
    assert "copyModalJson()" in html and "copyModalJson" in audit_js
    assert ".phase-bar-fill" in css
    assert "phase-${ph.toLowerCase()}-bar" in app_js
    assert "btn_copy_json" in i18n
    assert "?v=3." in html
    assert "v3." in readme and ("130+" in readme or "135+" in readme)
    assert "v3." in slides and ("130+" in slides or "135+" in slides)
