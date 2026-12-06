"""Phases 245-248 tests: 24h auto-play time scrubber, active preset styling, and v3.17.0 parity."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_scrubber_autoplay_v317() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert 'id="btn-scrubber-play"' in html
    assert "toggleScrubberPlay()" in html
    assert "?v=3.17.0" in html
    assert ".scrubber-preset-btn.active" in css
    assert "toggleScrubberPlay" in audit_js
    assert "btn_scrubber_play" in i18n
