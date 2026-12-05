"""Tests for Phases 69-74: monitoring compose, i18n.js, FINAL_REPORT.md, and UI-backed APIs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

ROOT = Path(__file__).resolve().parent.parent


def test_monitoring_compose_i18n_and_final_report_exist():
    mon = (ROOT / "docker-compose.monitoring.yml").read_text(encoding="utf-8")
    assert "prometheus:" in mon
    assert "grafana:" in mon

    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    assert "nav_overview" in i18n
    assert "Genel Özet" in i18n

    report = (ROOT / "docs" / "FINAL_REPORT.md").read_text(encoding="utf-8")
    assert "COM473" in report
    assert "GridBalance-IoT" in report


def test_spot_tariff_remote_start_and_site_sync():
    client = TestClient(app)

    sites = client.get("/api/sites")
    assert sites.status_code == 200
    assert "Istanbul" in sites.json()[0]["name"]

    sp = client.post("/api/tariff/spot", json={"spot_price_tl": 7.25})
    assert sp.status_code == 200
    assert sp.json()["tariff_rate_per_kwh"] == 7.25
    client.post("/api/tariff/spot", json={"spot_price_tl": None})

    rs = client.post("/api/evse/evse-2/remote-start", json={"idTag": "RFID-UI-01", "connectorId": 1})
    assert rs.status_code == 200
    assert rs.json()["status"] == "Accepted"
