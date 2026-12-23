"""API, thermal derating, ToU tariff, CSV export, and session history tests."""

from fastapi.testclient import TestClient

from backend.load_balancer import LoadBalancer
from backend.main import app


def test_thermal_derating_calculation():
    lb = LoadBalancer()
    assert lb.effective_feeder_limit(45.0) == 100.0
    assert lb.effective_feeder_limit(65.0) == 100.0
    assert lb.effective_feeder_limit(80.0) == 85.0
    assert lb.effective_feeder_limit(110.0) == 60.0  # Floored at 60 A


def test_rest_api_endpoints_and_csv_export():
    client = TestClient(app)

    assert client.get("/api/health").status_code == 200

    snap_res = client.get("/api/snapshot")
    assert snap_res.status_code == 200
    snap = snap_res.json()
    assert "tariff_tier" in snap
    assert "effective_feeder_limit_a" in snap
    assert "forecast" in snap
    assert set(snap["phase_loads_a"].keys()) == {"L1", "L2", "L3"}

    # Switch mode
    mode_res = client.post("/api/mode", json={"mode": "soc_priority"})
    assert mode_res.status_code == 200
    assert mode_res.json()["allocation_mode"] == "soc_priority"

    # Trigger thermal derating (85 C -> 80 A effective limit)
    derate_res = client.post("/api/derating", json={"transformer_temp_c": 85.0})
    assert derate_res.status_code == 200
    assert derate_res.json()["effective_feeder_limit_a"] == 80.0

    # Restore nominal temp
    client.post("/api/derating", json={"transformer_temp_c": 45.0})

    # Non-standard JSON floats and non-finite query caps are rejected, not clamped silently.
    nan_res = client.post(
        "/api/derating", content='{"transformer_temp_c": NaN}', headers={"Content-Type": "application/json"}
    )
    assert nan_res.status_code == 422
    bad_cap = client.post("/api/evse/evse-1/cap?cap_a=nan")
    assert bad_cap.status_code == 400
    bad_config = client.post(
        "/api/config", content='{"safety_margin_a": NaN}', headers={"Content-Type": "application/json"}
    )
    assert bad_config.status_code == 422

    # Sessions & OCPP endpoints
    assert client.get("/api/sessions").status_code == 200
    assert client.get("/api/evse/evse-1/ocpp").status_code == 200

    # CSV export
    csv_res = client.get("/api/export/csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "managed_total_a" in csv_res.text
