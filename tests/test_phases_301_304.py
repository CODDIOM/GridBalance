"""Phases 301-304 tests: WebSocket OCPP 2.0.1 SetVariables/NotifyReport & multi-EVSE selector."""

import json
from pathlib import Path

from backend.control_core import ControlCoreState
from backend.ocpp_ws import process_ocpp_frame

ROOT = Path(__file__).resolve().parent.parent


def test_ws_ocpp201_set_variables_and_notify_report() -> None:
    core = ControlCoreState(db_path=":memory:")
    set_req = json.dumps(
        [
            2,
            "ws-set-1",
            "SetVariables",
            {
                "setVariableData": [
                    {
                        "component": {"name": "SmartChargingCtrlr"},
                        "variable": {"name": "MaxCurrentA"},
                        "attributeValue": "22.0",
                    },
                    {
                        "component": {"name": "SmartChargingCtrlr"},
                        "variable": {"name": "MaxCurrentA"},
                        "attributeValue": "45.0",
                    },
                ]
            },
        ]
    )
    reply_raw = process_ocpp_frame("evse-2", set_req, core)
    assert reply_raw is not None
    reply = json.loads(reply_raw)
    assert reply[0] == 3 and reply[1] == "ws-set-1"
    statuses = [item["attributeStatus"] for item in reply[2]["setVariableResult"]]
    assert statuses == ["Accepted", "Rejected"]
    assert core.evses["evse-2"].allocated_limit_a == 22.0

    rep_req = json.dumps([2, "ws-rep-1", "NotifyReport", {"requestId": 7, "seqNo": 0}])
    rep_raw = process_ocpp_frame("evse-2", rep_req, core)
    assert rep_raw is not None
    assert json.loads(rep_raw)[0] == 3
    actions = {entry["action"] for entry in core.ocpp_log}
    assert {"SetVariables", "NotifyReport"}.issubset(actions)


def test_phases_301_304_multi_evse_selector_ui() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    audit_js = (ROOT / "frontend" / "audit.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")

    assert 'id="ocpp-evse-select"' in html
    assert "getOcppTargetEvse" in audit_js
    assert "unlockConnector()" in html and "clearOcppCache()" in html
    assert "Konektör Kilidini Aç" in i18n
    assert "?v=3." in html
