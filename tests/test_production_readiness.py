"""Production readiness tests: rate limiting, tracked schema migrations, and multi-site registry."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app
from backend.routers.security import reset_rate_limiter


def test_write_rate_limiter_enforces_429_and_retry_after(monkeypatch):
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_RATE_LIMIT_RPM", "2")
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        assert client.post("/api/tariff/spot", json={"spot_price_tl": 3.1}).status_code == 200
        assert client.post("/api/tariff/spot", json={"spot_price_tl": 3.2}).status_code == 200
        blocked = client.post("/api/tariff/spot", json={"spot_price_tl": 3.3})
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1
    finally:
        reset_rate_limiter()
        app.state.core = prev_core


def test_tracked_schema_migrations_and_multi_site_registry():
    reset_rate_limiter()
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        mig = client.get("/api/schema/migrations")
        assert mig.status_code == 200
        names = [m["name"] for m in mig.json()["migrations"]]
        assert names == ["001_session_cost_tl", "002_audit_hash_chain", "003_sites_registry"]

        # Primary site seeded; register and delete a secondary site
        reg = client.post(
            "/api/sites",
            json={
                "site_id": "site2",
                "name": "Engineering Block B Transformer",
                "feeder_limit_a": 160.0,
                "safety_margin_a": 2.0,
            },
        )
        assert reg.status_code == 200
        sites = client.get("/api/sites").json()
        assert [s["site_id"] for s in sites] == ["site1", "site2"]
        assert sites[1]["feeder_limit_a"] == 160.0

        # Primary site cannot be deleted; secondary site can
        assert client.delete("/api/sites/site1").status_code == 400
        assert client.delete("/api/sites/site2").status_code == 200
        assert [s["site_id"] for s in client.get("/api/sites").json()] == ["site1"]
    finally:
        app.state.core = prev_core


def test_ocpp_201_security_event_and_transaction_event():
    reset_rate_limiter()
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        with client.websocket_connect("/ocpp/evse-1", subprotocols=["ocpp2.0.1"]) as ws:
            assert ws.accepted_subprotocol == "ocpp2.0.1"
            ws.send_text(
                json.dumps(
                    [
                        2,
                        "sec-1",
                        "SecurityEventNotification",
                        {"type": "TamperDetectionActivated", "techInfo": "Enclosure opened"},
                    ]
                )
            )
            assert json.loads(ws.receive_text()) == [3, "sec-1", {}]
            assert app.state.core.alerts[0].severity == "critical"

            ws.send_text(json.dumps([2, "tx-1", "TransactionEvent", {"eventType": "Started"}]))
            assert json.loads(ws.receive_text())[2]["chargingPriority"] == 0

            ws.send_text(
                json.dumps(
                    [
                        2,
                        "gv-1",
                        "GetVariables",
                        {"getVariableData": [{"component": {"name": "SmartChargingCtrlr"}, "variable": {"name": "MaxCurrentA"}}]},
                    ]
                )
            )
            gv_res = json.loads(ws.receive_text())[2]["getVariableResult"]
            assert gv_res[0]["attributeStatus"] == "Accepted"
    finally:
        app.state.core = prev_core

