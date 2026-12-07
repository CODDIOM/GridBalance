"""Phases 273-276 tests: live SHA-256 audit badge, OCPP 2.0.1 label, and v3.23.0 sync."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_audit_integrity_badge_and_v323_sync() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")

    assert 'id="audit-integrity-badge"' in html
    assert "OCPP 1.6J / 2.0.1" in html
    assert "styles.css?v=3.23.0" in html
    assert "/api/audit/verify" in audit_js
    assert "audit-integrity-badge" in audit_js
