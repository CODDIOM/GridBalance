"""Tests for Phases 59-64: LoadForecaster, /api/forecast, spot tariff, session & CSV filters."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.forecaster import LoadForecaster
from backend.main import app, state


def test_load_forecaster_trend_and_risk():
    fc = LoadForecaster(window_size=10)
    for val in (40.0, 45.0, 55.0, 65.0, 75.0, 85.0):
        fc.record(val)
    pred = fc.predict(current_base_a=85.0, effective_limit_a=100.0, safety_margin_a=1.0)
    assert pred["predicted_base_5m_a"] > 60.0
    assert pred["congestion_risk"] in ("medium", "high")
    assert pred["sample_count"] == 6


def test_forecast_spot_tariff_and_filtered_endpoints():
    client = TestClient(app)

    # Phase 60: Forecast endpoint
    fc_res = client.get("/api/forecast")
    assert fc_res.status_code == 200
    fc_data = fc_res.json()
    assert "predicted_base_5m_a" in fc_data
    assert "predicted_headroom_15m_a" in fc_data
    assert fc_data["congestion_risk"] in ("low", "medium", "high")

    # Phase 61: Dynamic Spot Tariff
    sp = client.post("/api/tariff/spot", json={"spot_price_tl": 6.75})
    assert sp.status_code == 200
    assert sp.json()["tariff_tier"] == "spot"
    assert sp.json()["tariff_rate_per_kwh"] == 6.75

    # Reset back to ToU
    rst = client.post("/api/tariff/spot", json={"spot_price_tl": None})
    assert rst.status_code == 200
    assert rst.json()["tariff_tier"] != "spot"

    # Phase 62: Filtered sessions
    sid = f"test-s1-{uuid4().hex[:6]}"
    state.db.upsert_session(
        {
            "session_id": sid,
            "evse_id": "evse-1",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "ended_at": None,
            "energy_kwh": 2.5,
            "peak_current_a": 18.0,
            "throttle_events": 1,
            "status": "active",
        }
    )
    sess_res = client.get("/api/sessions?evse_id=evse-1&status=active")
    assert sess_res.status_code == 200
    assert any(s["session_id"] == sid for s in sess_res.json())

    # Phase 63: Filtered CSV export
    csv_res = client.get("/api/export/csv?mode=equal")
    assert csv_res.status_code == 200
    assert "managed_total_a" in csv_res.text
