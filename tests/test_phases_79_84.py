"""Tests for Phases 79-84: session cost_tl, /api/billing, OCPP Reset/GetConfiguration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app, state


def test_session_cost_tl_and_billing_endpoint():
    client = TestClient(app)
    sid = f"bill-s1-{uuid4().hex[:6]}"
    state.db.upsert_session(
        {
            "session_id": sid,
            "evse_id": "evse-1",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "ended_at": None,
            "energy_kwh": 5.0,
            "cost_tl": 16.0,
            "peak_current_a": 22.0,
            "throttle_events": 0,
            "status": "active",
        }
    )
    sess = client.get("/api/sessions?evse_id=evse-1").json()
    match = next(s for s in sess if s["session_id"] == sid)
    assert match["cost_tl"] == 16.0

    bill = client.get("/api/billing")
    assert bill.status_code == 200
    bdata = bill.json()
    assert "per_evse" in bdata
    assert bdata["per_evse"]["evse-1"]["cost_tl"] >= 16.0


def test_ocpp_get_configuration_and_reset():
    client = TestClient(app)

    rst = client.post("/api/evse/evse-3/reset?reset_type=Soft")
    assert rst.status_code == 200
    assert rst.json()["status"] == "Accepted"
    assert rst.json()["ocpp"]["action"] == "Reset"

    with client.websocket_connect("/ocpp/evse-1", subprotocols=["ocpp1.6"]) as ws:
        ws.send_text(json.dumps([2, "cfg-1", "GetConfiguration", {}]))
        cfg_res = json.loads(ws.receive_text())
        assert cfg_res[0] == 3
        keys = {k["key"] for k in cfg_res[2]["configurationKey"]}
        assert "MeterValueSampleInterval" in keys

        ws.send_text(json.dumps([2, "rst-ws-1", "Reset", {"type": "Hard"}]))
        rst_res = json.loads(ws.receive_text())
        assert rst_res[2]["status"] == "Accepted"
