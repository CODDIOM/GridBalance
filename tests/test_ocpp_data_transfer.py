"""Tests for OCPP 2.0.1 DataTransfer validation, dispatch, history and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_data_transfer as transfer_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_data_transfer import (
    DataTransferStore,
    get_data_transfer_store,
    handle_data_transfer_action,
)
from backend.ocpp_ws import process_ocpp_frame

BASE_TS = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def _call(core: Any, evse_id: str, uid: str, payload: Any) -> list[Any]:
    return json.loads(handle_data_transfer_action(evse_id, uid, "DataTransfer", payload, core))


def test_data_transfer_schema_validation_and_vendor_message_statuses() -> None:
    core = ControlCoreState(db_path=":memory:")
    store = get_data_transfer_store(core)
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, "vendorId must be 1-255 safe characters"),
        ({"vendorId": ""}, "vendorId must be 1-255 safe characters"),
        ({"vendorId": "   "}, "vendorId must be 1-255 safe characters"),
        ({"vendorId": 123}, "vendorId must be 1-255 safe characters"),
        ({"vendorId": "x" * 256}, "vendorId must be 1-255 safe characters"),
        ({"vendorId": "bad\x01vendor"}, "vendorId must be 1-255 safe characters"),
        ({"vendorId": "GridBalance", "messageId": 123}, "messageId must be 1-50 safe characters"),
        ({"vendorId": "GridBalance", "messageId": ""}, "messageId must be 1-50 safe characters"),
        ({"vendorId": "GridBalance", "messageId": "x" * 51}, "messageId must be 1-50 safe characters"),
        ({"vendorId": "GridBalance", "messageId": "bad\x7fid"}, "messageId must be 1-50 safe characters"),
        ({"vendorId": "GridBalance", "data": 123}, "data must be a 0-512 character control-free string"),
        ({"vendorId": "GridBalance", "data": "x" * 513}, "data must be a 0-512 character control-free string"),
        ({"vendorId": "GridBalance", "data": "bad\x00data"}, "data must be a 0-512 character control-free string"),
    ]
    for index, (payload, expected_reason) in enumerate(bad_payloads):
        reply = _call(core, "evse-1", f"dt-bad-{index}", payload)
        assert reply == [4, f"dt-bad-{index}", "FormationViolation", expected_reason, {}], payload
        alert = core.alerts[0]
        assert alert.severity == "warning"
        assert alert.message == f"OCPP 2.0.1 DataTransfer rejected ({expected_reason})."
    assert store.summary("evse-1") == {"count": 0, "accepted": 0, "last": None, "history": []}

    unknown_vendor = _call(core, "evse-1", "dt-uv", {"vendorId": "Acme", "messageId": "Ping"})
    assert unknown_vendor == [3, "dt-uv", {"status": "UnknownVendorId"}]
    assert core.alerts[0].severity == "warning"
    assert core.alerts[0].message == "OCPP 2.0.1 DataTransfer rejected (unknown vendor Acme)."

    unknown_message = _call(core, "evse-1", "dt-um", {"vendorId": "GridBalance", "messageId": "Reboot"})
    assert unknown_message == [3, "dt-um", {"status": "UnknownMessageId"}]
    assert core.alerts[0].severity == "warning"
    assert core.alerts[0].message == (
        "OCPP 2.0.1 DataTransfer rejected (unknown message Reboot for vendor GridBalance)."
    )

    missing_message = _call(core, "evse-1", "dt-mm", {"vendorId": "GridBalance"})
    assert missing_message == [3, "dt-mm", {"status": "UnknownMessageId"}]
    assert core.alerts[0].message == (
        "OCPP 2.0.1 DataTransfer rejected (unknown message - for vendor GridBalance)."
    )

    ping = _call(core, "evse-1", "dt-ping", {"vendorId": "GridBalance", "messageId": "Ping"})
    assert ping == [3, "dt-ping", {"status": "Accepted", "data": "pong"}]
    assert core.alerts[0].severity == "info"
    assert core.alerts[0].message == "OCPP 2.0.1 DataTransfer accepted (vendor GridBalance, message Ping)."
    assert core.last_commands["evse-1"] == {
        "action": "DataTransfer",
        "vendorId": "GridBalance",
        "messageId": "Ping",
    }

    boundary_vendor = _call(core, "evse-1", "dt-bv", {"vendorId": "v" * 255, "messageId": "m" * 50})
    assert boundary_vendor == [3, "dt-bv", {"status": "UnknownVendorId"}]
    boundary_data = _call(
        core,
        "evse-1",
        "dt-bd",
        {"vendorId": "GridBalance", "messageId": "Ping", "data": "x" * 512},
    )
    assert boundary_data == [3, "dt-bd", {"status": "Accepted", "data": "pong"}]

    summary = store.summary("evse-1")
    assert summary["count"] == 6 and summary["accepted"] == 2
    assert [item["status"] for item in summary["history"]] == [
        "Accepted",
        "UnknownVendorId",
        "Accepted",
        "UnknownMessageId",
        "UnknownMessageId",
        "UnknownVendorId",
    ]
    last_log = core.ocpp_log[0]
    assert last_log["action"] == "DataTransfer"
    assert last_log["payload"] == {
        "status": "Accepted",
        "sequence": 6,
        "vendorId": "GridBalance",
        "messageId": "Ping",
    }


def test_v2g_dispatch_bounds_and_status_query() -> None:
    core = ControlCoreState(db_path=":memory:")
    ev = core.evses["evse-1"]
    ev.connected_vehicle = True
    ev.current_a = 11.5
    ev.v2g_enabled = False
    ev.v2g_discharge_a = 0.0

    enabled = _call(
        core,
        "evse-1",
        "dt-v2g-1",
        {
            "vendorId": "GridBalance",
            "messageId": "V2GDispatch",
            "data": json.dumps({"enabled": True, "amps": 8.5}),
        },
    )
    assert enabled[0] == 3 and enabled[2]["status"] == "Accepted"
    assert json.loads(enabled[2]["data"]) == {"v2g_enabled": True, "v2g_discharge_a": 8.5}
    assert ev.v2g_enabled is True and ev.v2g_discharge_a == 8.5
    assert core.alerts[0].message == "OCPP 2.0.1 DataTransfer accepted (vendor GridBalance, message V2GDispatch)."

    default_amps = _call(
        core,
        "evse-1",
        "dt-v2g-2",
        {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": json.dumps({"enabled": True})},
    )
    assert default_amps[0] == 3 and default_amps[2]["status"] == "Accepted"
    assert ev.v2g_enabled is True and ev.v2g_discharge_a == 10.0

    low_bound = _call(
        core,
        "evse-1",
        "dt-v2g-3",
        {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": json.dumps({"amps": 6.0})},
    )
    assert low_bound[0] == 3 and low_bound[2]["status"] == "Accepted" and ev.v2g_discharge_a == 6.0
    high_bound = _call(
        core,
        "evse-1",
        "dt-v2g-4",
        {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": json.dumps({"amps": 16.0})},
    )
    assert high_bound[0] == 3 and high_bound[2]["status"] == "Accepted" and ev.v2g_discharge_a == 16.0

    disabled = _call(
        core,
        "evse-1",
        "dt-v2g-5",
        {
            "vendorId": "GridBalance",
            "messageId": "V2GDispatch",
            "data": json.dumps({"enabled": False, "amps": 8.0}),
        },
    )
    assert disabled[0] == 3 and disabled[2]["status"] == "Accepted"
    assert json.loads(disabled[2]["data"]) == {"v2g_enabled": False, "v2g_discharge_a": 0.0}
    assert ev.v2g_enabled is False and ev.v2g_discharge_a == 0.0

    ev.v2g_enabled = True
    ev.v2g_discharge_a = 9.0
    invalid_cases: list[tuple[dict[str, Any], str]] = [
        ({"vendorId": "GridBalance", "messageId": "V2GDispatch"}, "V2GDispatch requires JSON data"),
        (
            {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": "not-json"},
            "V2GDispatch data must be a JSON object",
        ),
        (
            {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": "[]"},
            "V2GDispatch data must be a JSON object",
        ),
        (
            {
                "vendorId": "GridBalance",
                "messageId": "V2GDispatch",
                "data": json.dumps({"enabled": "yes"}),
            },
            "V2GDispatch enabled must be a boolean",
        ),
        (
            {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": json.dumps({"amps": 5.9})},
            "V2GDispatch amps must be between 6.0 and 16.0",
        ),
        (
            {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": json.dumps({"amps": 16.1})},
            "V2GDispatch amps must be between 6.0 and 16.0",
        ),
        (
            {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": json.dumps({"amps": "8"})},
            "V2GDispatch amps must be between 6.0 and 16.0",
        ),
        (
            {"vendorId": "GridBalance", "messageId": "V2GDispatch", "data": json.dumps({"amps": True})},
            "V2GDispatch amps must be between 6.0 and 16.0",
        ),
    ]
    for index, (payload, expected_reason) in enumerate(invalid_cases):
        reply = _call(core, "evse-1", f"dt-bad-v2g-{index}", payload)
        assert reply == [3, f"dt-bad-v2g-{index}", {"status": "Rejected"}], payload
        alert = core.alerts[0]
        assert alert.severity == "warning"
        assert alert.message == f"OCPP 2.0.1 DataTransfer rejected ({expected_reason})."
        log_entry = core.ocpp_log[0]
        assert log_entry["action"] == "DataTransfer"
        assert log_entry["payload"]["status"] == "Rejected"
        assert log_entry["payload"]["reason"] == expected_reason
        assert ev.v2g_enabled is True and ev.v2g_discharge_a == 9.0

    unknown_evse = _call(
        core,
        "evse-missing",
        "dt-ue",
        {"vendorId": "GridBalance", "messageId": "GetStatus"},
    )
    assert unknown_evse == [3, "dt-ue", {"status": "Rejected"}]
    assert core.alerts[0].message == "OCPP 2.0.1 DataTransfer rejected (unknown EVSE)."

    status = _call(
        core,
        "evse-1",
        "dt-status",
        {"vendorId": "GridBalance", "messageId": "GetStatus"},
    )
    assert status[0] == 3 and status[2]["status"] == "Accepted"
    assert json.loads(status[2]["data"]) == {
        "connected_vehicle": True,
        "current_a": 11.5,
        "v2g_enabled": True,
        "v2g_discharge_a": 9.0,
    }

    wrong_vendor = _call(
        core,
        "evse-1",
        "dt-wv",
        {
            "vendorId": "Other",
            "messageId": "V2GDispatch",
            "data": json.dumps({"enabled": False}),
        },
    )
    assert wrong_vendor == [3, "dt-wv", {"status": "UnknownVendorId"}]
    assert ev.v2g_enabled is True and ev.v2g_discharge_a == 9.0


def test_data_transfer_history_bounds_and_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(transfer_module, "MAX_HISTORY_PER_EVSE", 2)
    store = DataTransferStore()
    fields = {"vendorId": "GridBalance", "messageId": "Ping", "data": None}
    first = store.record("evse-1", fields, "Accepted", now_ts=BASE_TS)
    second = store.record("evse-1", {**fields, "messageId": "Nope"}, "UnknownMessageId", now_ts=BASE_TS + 1.0)
    third = store.record("evse-1", fields, "Rejected", now_ts=BASE_TS + 2.0)
    assert first["sequence"] == 1 and second["sequence"] == 2 and third["sequence"] == 3
    assert first["timestamp"] == _iso(BASE_TS)
    assert second["status"] == "UnknownMessageId" and third["status"] == "Rejected"

    summary = store.summary("evse-1")
    assert summary["count"] == 2 and summary["accepted"] == 0
    assert [item["sequence"] for item in summary["history"]] == [3, 2]
    assert summary["last"] is not None and summary["last"]["sequence"] == 3

    fourth = store.record("evse-1", fields, "Accepted", now_ts=BASE_TS + 3.0)
    assert fourth["sequence"] == 4
    bounded = store.summary("evse-1")
    assert bounded["count"] == 2 and bounded["accepted"] == 1
    assert [item["sequence"] for item in bounded["history"]] == [4, 3]
    assert bounded["last"] is not None and bounded["last"]["status"] == "Accepted"

    other = store.record("evse-2", fields, "Accepted", now_ts=BASE_TS + 4.0)
    assert other["sequence"] == 1
    assert store.summary("evse-2")["count"] == 1 and store.summary("evse-2")["accepted"] == 1
    assert store.summary("evse-3") == {"count": 0, "accepted": 0, "last": None, "history": []}


def test_ws_data_transfer_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    ev = core.evses["evse-1"]
    ev.connected_vehicle = True
    ev.current_a = 9.0

    dispatch = _ws(
        core,
        "evse-1",
        "dt-ws-1",
        "DataTransfer",
        {
            "vendorId": "GridBalance",
            "messageId": "V2GDispatch",
            "data": json.dumps({"enabled": True, "amps": 7.5}),
        },
    )
    assert dispatch[0] == 3 and dispatch[1] == "dt-ws-1"
    assert dispatch[2]["status"] == "Accepted"
    assert json.loads(dispatch[2]["data"]) == {"v2g_enabled": True, "v2g_discharge_a": 7.5}
    assert ev.v2g_enabled is True and ev.v2g_discharge_a == 7.5
    accepted_alert = core.alerts[0]
    assert accepted_alert.severity == "info"
    assert accepted_alert.message == (
        "OCPP 2.0.1 DataTransfer accepted (vendor GridBalance, message V2GDispatch)."
    )
    accepted_log = next(
        entry for entry in core.ocpp_log if entry["action"] == "DataTransfer" and entry["payload"]["sequence"] == 1
    )
    assert accepted_log["payload"] == {
        "status": "Accepted",
        "sequence": 1,
        "vendorId": "GridBalance",
        "messageId": "V2GDispatch",
    }
    assert core.last_commands["evse-1"] == {
        "action": "DataTransfer",
        "vendorId": "GridBalance",
        "messageId": "V2GDispatch",
    }

    status = _ws(core, "evse-1", "dt-ws-2", "DataTransfer", {"vendorId": "GridBalance", "messageId": "GetStatus"})
    assert status[0] == 3 and status[2]["status"] == "Accepted"
    assert json.loads(status[2]["data"])["v2g_discharge_a"] == 7.5
    assert core.alerts[0].severity == "info"
    assert core.alerts[0].message == "OCPP 2.0.1 DataTransfer accepted (vendor GridBalance, message GetStatus)."

    unknown_vendor = _ws(core, "evse-1", "dt-ws-3", "DataTransfer", {"vendorId": "Acme", "messageId": "Ping"})
    assert unknown_vendor == [3, "dt-ws-3", {"status": "UnknownVendorId"}]
    unknown_vendor_alert = core.alerts[0]
    assert unknown_vendor_alert.severity == "warning"
    assert unknown_vendor_alert.message == "OCPP 2.0.1 DataTransfer rejected (unknown vendor Acme)."

    unknown_message = _ws(
        core,
        "evse-1",
        "dt-ws-4",
        "DataTransfer",
        {"vendorId": "GridBalance", "messageId": "Nope"},
    )
    assert unknown_message == [3, "dt-ws-4", {"status": "UnknownMessageId"}]
    assert core.alerts[0].severity == "warning"
    assert core.alerts[0].message == (
        "OCPP 2.0.1 DataTransfer rejected (unknown message Nope for vendor GridBalance)."
    )

    rejected = _ws(
        core,
        "evse-1",
        "dt-ws-5",
        "DataTransfer",
        {
            "vendorId": "GridBalance",
            "messageId": "V2GDispatch",
            "data": json.dumps({"enabled": True, "amps": 20.0}),
        },
    )
    assert rejected == [3, "dt-ws-5", {"status": "Rejected"}]
    rejected_alert = core.alerts[0]
    assert rejected_alert.severity == "warning"
    assert rejected_alert.message == (
        "OCPP 2.0.1 DataTransfer rejected (V2GDispatch amps must be between 6.0 and 16.0)."
    )
    assert ev.v2g_enabled is True and ev.v2g_discharge_a == 7.5
    assert core.last_commands["evse-1"] == {
        "action": "DataTransfer",
        "vendorId": "GridBalance",
        "messageId": "V2GDispatch",
    }

    invalid = _ws(core, "evse-1", "dt-ws-6", "DataTransfer", {"messageId": "Ping"})
    assert invalid == [
        4,
        "dt-ws-6",
        "FormationViolation",
        "vendorId must be 1-255 safe characters",
        {},
    ]
    invalid_alert = core.alerts[0]
    assert invalid_alert.severity == "warning"
    assert invalid_alert.message == (
        "OCPP 2.0.1 DataTransfer rejected (vendorId must be 1-255 safe characters)."
    )
    assert core.last_commands["evse-1"] == {
        "action": "DataTransfer",
        "vendorId": "GridBalance",
        "messageId": "V2GDispatch",
    }

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["data_transfer"]
    assert summary["count"] == 5 and summary["accepted"] == 2
    assert [item["sequence"] for item in summary["history"]] == [5, 4, 3, 2, 1]
    assert [item["status"] for item in summary["history"]] == [
        "Rejected",
        "UnknownMessageId",
        "UnknownVendorId",
        "Accepted",
        "Accepted",
    ]
    assert summary["last"] is not None and summary["last"]["messageId"] == "V2GDispatch"


def test_data_transfer_store_isolation_and_handler_fallback() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_data_transfer_store(core_a)
    assert store_a is get_data_transfer_store(core_a) and store_a is not get_data_transfer_store(core_b)

    first = _ws(core_a, "evse-1", "dt-iso-1", "DataTransfer", {"vendorId": "GridBalance", "messageId": "Ping"})
    assert first == [3, "dt-iso-1", {"status": "Accepted", "data": "pong"}]
    second = _ws(core_a, "evse-2", "dt-iso-2", "DataTransfer", {"vendorId": "GridBalance", "messageId": "Ping"})
    assert second == [3, "dt-iso-2", {"status": "Accepted", "data": "pong"}]
    assert store_a.summary("evse-1")["history"][0]["sequence"] == 1
    assert store_a.summary("evse-2")["history"][0]["sequence"] == 1
    assert get_data_transfer_store(core_b).summary("evse-1") == {
        "count": 0,
        "accepted": 0,
        "last": None,
        "history": [],
    }

    fallback = json.loads(
        handle_data_transfer_action("evse-1", "dt-x", "NoSuchDataTransferAction", {}, core_a)
    )
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"

    invalid_b = _ws(core_b, "evse-1", "dt-iso-3", "DataTransfer", {"vendorId": ""})
    assert invalid_b[0] == 4 and invalid_b[2] == "FormationViolation"
    assert store_a.summary("evse-1")["count"] == 1
    assert get_data_transfer_store(core_b).summary("evse-1")["count"] == 0
    assert core_b.alerts[0].message == (
        "OCPP 2.0.1 DataTransfer rejected (vendorId must be 1-255 safe characters)."
    )

    boundary = _ws(
        core_b,
        "evse-1",
        "dt-iso-4",
        "DataTransfer",
        {"vendorId": "v" * 255, "messageId": "m" * 50, "data": "x" * 512},
    )
    assert boundary == [3, "dt-iso-4", {"status": "UnknownVendorId"}]
    assert get_data_transfer_store(core_b).summary("evse-1")["count"] == 1
