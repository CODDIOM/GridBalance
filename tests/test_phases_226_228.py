"""Phases 226-228 tests: pure light theme, animations, glassmorphic topbar, and v3.12.0 parity."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_pure_light_theme_and_modern_animations() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    chart_js = (ROOT / "frontend" / "chart.js").read_text(encoding="utf-8")

    assert 'data-theme="light"' in html
    assert 'id="btn-theme"' not in html
    assert "styles.css?v=3.12.0" in html
    assert "?v=3.12.0" in html

    assert "--bg: #f4f7fb;" in css
    assert "#0b1120" not in css
    assert "@keyframes fadeSlideUp" in css
    assert "prefers-reduced-motion" in css
    assert 'applyTheme("light")' in chart_js
