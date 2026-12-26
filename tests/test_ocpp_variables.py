"""Tests for OCPP 2.0.1 device-model variables and NotifyReport ingestion."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_variables as variables_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_variables import (
    MAX_GET_BATCH,
    MAX_REPORT_ITEMS,
    MAX_SET_BATCH,
    VariableStore,
    get_variable_store,
    handle_variable_action,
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


def _var(component: str, variable: str, **extra: Any) -> dict[str, Any]:
    return {
        "component": {"name": component},
        "variable": {"name": variable},
        **extra,
    }


def _core_with_evse() -> tuple[ControlCoreState, Any]:
    core = ControlCoreState(db_path=":memory:")
    ev = core.evses["evse-1"]
    ev.allocated_limit_a = 16.0
    ev.phases = 3
    ev.assigned_phase = "L2"
    ev.v2g_enabled = True
    ev.soc_pct = 42.5
    ev.target_soc_pct = 80.0
    ev.connected_vehicle = True
    return core, ev


def test_get_variables_validation_and_statuses() -> None:
    core, _ev = _core_with_evse()
    store = VariableStore()
    ev = core.evses["evse-1"]
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, f"getVariableData must be a non-empty list of at most {MAX_GET_BATCH} entries"),
        ({"getVariableData": []}, f"getVariableData must be a non-empty list of at most {MAX_GET_BATCH} entries"),
        (
            {"getVariableData": [_var("EVSE", "SoCPct")] * (MAX_GET_BATCH + 1)},
            f"getVariableData must be a non-empty list of at most {MAX_GET_BATCH} entries",
        ),
        ({"getVariableData": ["not-an-object"]}, "entry must be an object"),
        ({"getVariableData": [{"component": {}, "variable": {"name": "SoCPct"}}]}, "component.name must be a string"),
        (
            {"getVariableData": [{"component": {"name": ""}, "variable": {"name": "SoCPct"}}]},
            "component.name must be 1-64 characters",
        ),
        (
            {"getVariableData": [{"component": {"name": "EV\x01SE"}, "variable": {"name": "SoCPct"}}]},
            "component.name contains control characters",
        ),
        (
            {"getVariableData": [_var("EVSE", "x" * 65)]},
            "variable.name must be 1-64 characters",
        ),
        (
            {"getVariableData": [{"component": {"name": "EVSE"}, "variable": {"name": "Bad\x7f"}}]},
            "variable.name contains control characters",
        ),
    ]
    for payload, expected_error in bad_payloads:
        ok, error, results = store.get_variables("evse-1", ev, payload)
        assert not ok and error and results == [], payload
        assert expected_error in error

    batch = [
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeType="Target"),
        _var("SmartChargingCtrlr", "ChargingRateUnit", attributeType="Bogus"),
        _var("EVSE", "Phases"),
        _var("EVSE", "AssignedPhase"),
        _var("EVSE", "V2GEnabled"),
        _var("EVSE", "SoCPct"),
        _var("EVSE", "TargetSoCPct"),
        _var("EVSE", "ConnectedVehicle"),
        _var("Meter", "ImportA"),
        _var("EVSE", "NoSuchVariable"),
    ]
    ok, error, results = store.get_variables("evse-1", ev, {"getVariableData": batch})
    assert ok and error == "" and len(results) == len(batch)
    by_name = {item["variable"]["name"]: item for item in results}
    expected_values = {
        "MaxCurrentA": "16.0",
        "ChargingRateUnit": "A",
        "Phases": "3",
        "AssignedPhase": "L2",
        "V2GEnabled": "true",
        "SoCPct": "42.5",
        "TargetSoCPct": "80.0",
        "ConnectedVehicle": "true",
    }
    for name, value in expected_values.items():
        assert by_name[name]["attributeStatus"] == "Accepted", name
        assert by_name[name]["attributeValue"] == value, name
        assert by_name[name]["component"]["name"] in ("EVSE", "SmartChargingCtrlr")
        assert by_name[name]["variable"]["name"] == name
    assert by_name["MaxCurrentA"]["attributeType"] == "Target"
    assert "attributeType" not in by_name["ChargingRateUnit"]
    assert by_name["ImportA"]["attributeStatus"] == "UnknownComponent"
    assert "attributeValue" not in by_name["ImportA"]
    assert by_name["NoSuchVariable"]["attributeStatus"] == "UnknownVariable"
    assert "attributeValue" not in by_name["NoSuchVariable"]

    ok, _, unknown_evse = store.get_variables("evse-unknown", None, {"getVariableData": batch[:2]})
    assert ok and [item["attributeValue"] for item in unknown_evse] == ["32.0", "A"]


def test_set_variables_validation_bounds_and_live_application() -> None:
    core, ev = _core_with_evse()
    store = VariableStore()
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, f"setVariableData must be a non-empty list of at most {MAX_SET_BATCH} entries"),
        ({"setVariableData": []}, f"setVariableData must be a non-empty list of at most {MAX_SET_BATCH} entries"),
        (
            {"setVariableData": [_var("EVSE", "Phases", attributeValue="1")] * (MAX_SET_BATCH + 1)},
            f"setVariableData must be a non-empty list of at most {MAX_SET_BATCH} entries",
        ),
        ({"setVariableData": [{"component": "EVSE", "variable": {"name": "Phases"}}]}, "component must be an object"),
        (
            {"setVariableData": [{"component": {"name": "EVSE"}, "variable": {"name": "Bad\x01"}}]},
            "variable.name contains control characters",
        ),
    ]
    for payload, expected_error in bad_payloads:
        ok, error, results, accepted = store.set_variables("evse-1", ev, payload)
        assert not ok and error and results == [] and accepted == 0, payload
        assert expected_error in error
    assert ev.allocated_limit_a == 16.0 and ev.phases == 3

    batch_one = [
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="22.0"),
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="45.0"),
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="5.9"),
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="nan"),
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="abc"),
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue=22),
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue=""),
        _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="16\x01"),
        _var("SmartChargingCtrlr", "ChargingRateUnit", attributeValue="A"),
        _var("EVSE", "SoCPct", attributeValue="50"),
        _var("EVSE", "ConnectedVehicle", attributeValue="true"),
        _var("Meter", "ImportA", attributeValue="10"),
        _var("EVSE", "NoSuchVariable", attributeValue="1"),
        _var("EVSE", "Phases", attributeValue="1"),
        _var("EVSE", "Phases", attributeValue="2"),
        _var("EVSE", "Phases", attributeValue="3.0"),
    ]
    batch_two = [
        _var("EVSE", "AssignedPhase", attributeValue="L3"),
        _var("EVSE", "AssignedPhase", attributeValue="L4"),
        _var("EVSE", "V2GEnabled", attributeValue="TRUE"),
        _var("EVSE", "V2GEnabled", attributeValue="yes"),
        _var("EVSE", "TargetSoCPct", attributeValue="95.5"),
        _var("EVSE", "TargetSoCPct", attributeValue="9.9"),
        _var("EVSE", "TargetSoCPct", attributeValue="100.1"),
    ]
    ok_one, error_one, results_one, accepted_one = store.set_variables(
        "evse-1", ev, {"setVariableData": batch_one}
    )
    ok_two, error_two, results_two, accepted_two = store.set_variables(
        "evse-1", ev, {"setVariableData": batch_two}
    )
    assert ok_one and ok_two and error_one == "" and error_two == ""
    results = results_one + results_two
    acceptable = [item for item in results if item["attributeStatus"] == "Accepted"]
    assert len(results) == len(batch_one) + len(batch_two) and accepted_one + accepted_two == len(acceptable) == 5
    statuses = [item["attributeStatus"] for item in results]
    expected_statuses = [
        "Accepted",
        "Rejected",
        "Rejected",
        "Rejected",
        "Rejected",
        "Rejected",
        "Rejected",
        "Rejected",
        "Rejected",
        "Rejected",
        "Rejected",
        "UnknownComponent",
        "UnknownVariable",
        "Accepted",
        "Rejected",
        "Rejected",
        "Accepted",
        "Rejected",
        "Accepted",
        "Rejected",
        "Accepted",
        "Rejected",
        "Rejected",
    ]
    assert statuses == expected_statuses
    assert results[11]["component"] == {"name": "Meter"} and results[11]["variable"] == {"name": "ImportA"}

    assert ev.allocated_limit_a == 22.0
    assert ev.phases == 1
    assert ev.assigned_phase == "L3"
    assert ev.v2g_enabled is True
    assert ev.target_soc_pct == 95.5
    assert ev.soc_pct == 42.5 and ev.connected_vehicle is True

    summary = store.summary("evse-1")
    assert summary["overrides"] == {
        "MaxCurrentA": "22.0",
        "Phases": "1",
        "AssignedPhase": "L3",
        "V2GEnabled": "true",
        "TargetSoCPct": "95.5",
    }
    assert "MaxCurrentA" in summary["writable"] and "ChargingRateUnit" in summary["readOnly"]
    assert "SoCPct" in summary["readOnly"] and "NoSuchVariable" not in summary["overrides"]

    fetched = store.get_variables(
        "evse-1",
        ev,
        {
            "getVariableData": [
                _var("SmartChargingCtrlr", "MaxCurrentA"),
                _var("EVSE", "Phases"),
                _var("EVSE", "AssignedPhase"),
                _var("EVSE", "V2GEnabled"),
                _var("EVSE", "TargetSoCPct"),
            ]
        },
    )
    assert fetched[0] and [item["attributeValue"] for item in fetched[2]] == [
        "22.0",
        "1",
        "L3",
        "true",
        "95.5",
    ]

    toggle = store.set_variables("evse-1", ev, {"setVariableData": [_var("EVSE", "V2GEnabled", attributeValue="false")]})
    assert toggle[0] and toggle[3] == 1 and ev.v2g_enabled is False
    assert store.summary("evse-1")["overrides"]["V2GEnabled"] == "false"


def test_notify_report_validation_history_and_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(variables_module, "MAX_REPORT_HISTORY", 2)
    store = VariableStore()
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, "requestId must be a non-negative integer"),
        ({"requestId": True, "seqNo": 0}, "requestId must be a non-negative integer"),
        ({"requestId": -1, "seqNo": 0}, "requestId must be a non-negative integer"),
        ({"requestId": "1", "seqNo": 0}, "requestId must be a non-negative integer"),
        ({"requestId": 2_147_483_648, "seqNo": 0}, "requestId must be a non-negative integer"),
        ({"requestId": 1}, "seqNo must be a non-negative integer"),
        ({"requestId": 1, "seqNo": False}, "seqNo must be a non-negative integer"),
        ({"requestId": 1, "seqNo": -2}, "seqNo must be a non-negative integer"),
        ({"requestId": 1, "seqNo": 0, "generatedAt": "bad"}, "generatedAt must be an ISO-8601 timestamp"),
        ({"requestId": 1, "seqNo": 0, "reportData": {}}, f"reportData must be a list of at most {MAX_REPORT_ITEMS} entries"),
        (
            {"requestId": 1, "seqNo": 0, "reportData": [_var("EVSE", "SoCPct")] * (MAX_REPORT_ITEMS + 1)},
            f"reportData must be a list of at most {MAX_REPORT_ITEMS} entries",
        ),
        (
            {"requestId": 1, "seqNo": 0, "reportData": [{"component": {"name": ""}, "variable": {"name": "SoCPct"}}]},
            "component.name must be 1-64 characters",
        ),
        (
            {"requestId": 1, "seqNo": 0, "reportData": [{**_var("EVSE", "SoCPct"), "variableAttribute": {}}]},
            "variableAttribute must be a list of at most 8 entries",
        ),
        (
            {
                "requestId": 1,
                "seqNo": 0,
                "reportData": [{**_var("EVSE", "SoCPct"), "variableAttribute": [{}] * 9}],
            },
            "variableAttribute must be a list of at most 8 entries",
        ),
        (
            {
                "requestId": 1,
                "seqNo": 0,
                "reportData": [{**_var("EVSE", "SoCPct"), "variableAttribute": ["bad"]}],
            },
            "variableAttribute entries must be objects",
        ),
    ]
    for payload, expected_error in bad_payloads:
        ok, error, record = store.record_report("evse-1", payload, now_ts=BASE_TS)
        assert not ok and record is None and expected_error in error, payload
    assert store.summary("evse-1") == {
        "reportCount": 0,
        "lastReport": None,
        "overrides": {},
        "writable": list(variables_module._WRITABLE),
        "readOnly": list(variables_module._READ_ONLY),
    }

    first = store.record_report("evse-1", {"requestId": 1, "seqNo": 0}, now_ts=BASE_TS)
    assert first[0] and first[1] == "" and first[2] is not None
    assert first[2] == {
        "requestId": 1,
        "seqNo": 0,
        "generatedAt": None,
        "receivedAt": _iso(BASE_TS),
        "variableCount": 0,
        "variables": [],
    }

    full_payload = {
        "requestId": 2,
        "seqNo": 1,
        "generatedAt": "2027-01-15T10:00:00+02:00",
        "reportData": [
            {**_var("SmartChargingCtrlr", "MaxCurrentA"), "variableAttribute": [{"value": "16.0"}]},
            {**_var("EVSE", "SoCPct"), "variableAttribute": [{}, {}]},
        ],
    }
    second = store.record_report("evse-1", full_payload, now_ts=BASE_TS + 5.0)
    assert second[0] and second[2] is not None
    assert second[2]["requestId"] == 2 and second[2]["seqNo"] == 1
    assert second[2]["generatedAt"] == _iso(BASE_TS)
    assert second[2]["receivedAt"] == _iso(BASE_TS + 5.0)
    assert second[2]["variableCount"] == 2
    assert second[2]["variables"] == [
        {"component": "SmartChargingCtrlr", "variable": "MaxCurrentA", "attributeCount": 1},
        {"component": "EVSE", "variable": "SoCPct", "attributeCount": 2},
    ]

    third = store.record_report("evse-1", {"requestId": 3, "seqNo": 2}, now_ts=BASE_TS + 10.0)
    assert third[0] and third[2] is not None
    summary = store.summary("evse-1")
    assert summary["reportCount"] == 2
    assert summary["lastReport"] is not None
    assert summary["lastReport"]["requestId"] == 3 and summary["lastReport"]["seqNo"] == 2
    assert summary["lastReport"]["receivedAt"] == _iso(BASE_TS + 10.0)
    assert store.summary("evse-2")["reportCount"] == 0
    assert store.summary("evse-2")["lastReport"] is None


def test_ws_variable_actions_alerts_logs_and_device_model() -> None:
    core, ev = _core_with_evse()
    got = _ws(
        core,
        "evse-1",
        "var-1",
        "GetVariables",
        {"getVariableData": [_var("SmartChargingCtrlr", "MaxCurrentA")]},
    )
    assert got[0] == 3 and got[1] == "var-1"
    assert got[2]["getVariableResult"][0]["attributeStatus"] == "Accepted"
    assert got[2]["getVariableResult"][0]["attributeValue"] == "16.0"
    get_log = next(entry for entry in core.ocpp_log if entry["action"] == "GetVariables")
    assert get_log["payload"] == {"status": "Accepted", "count": 1, "accepted": 1}

    set_ok = _ws(
        core,
        "evse-1",
        "var-2",
        "SetVariables",
        {
            "setVariableData": [
                _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="18.5"),
                _var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="40.0"),
            ]
        },
    )
    assert set_ok[0] == 3 and set_ok[2]["setVariableResult"][0]["attributeStatus"] == "Accepted"
    assert set_ok[2]["setVariableResult"][1]["attributeStatus"] == "Rejected"
    assert ev.allocated_limit_a == 18.5
    assert any(a.message == "OCPP 2.0.1 SetVariables applied (1 accepted, 1 rejected)." for a in core.alerts)
    assert any(a.message.startswith("OCPP 2.0.1 SetVariables applied") and a.severity == "info" for a in core.alerts)
    set_log = next(entry for entry in core.ocpp_log if entry["action"] == "SetVariables")
    assert set_log["payload"]["status"] == "Accepted" and set_log["payload"]["accepted"] == 1
    assert set_log["payload"]["rejected"] == 1

    set_bad = _ws(core, "evse-1", "var-3", "SetVariables", {"setVariableData": []})
    assert set_bad == [
        4,
        "var-3",
        "FormationViolation",
        "setVariableData must be a non-empty list of at most 16 entries",
        {},
    ]
    assert any(
        a.message == "OCPP 2.0.1 SetVariables rejected (setVariableData must be a non-empty list of at most 16 entries)."
        for a in core.alerts
    )

    get_bad = _ws(core, "evse-1", "var-4", "GetVariables", {})
    assert get_bad == [
        4,
        "var-4",
        "FormationViolation",
        "getVariableData must be a non-empty list of at most 32 entries",
        {},
    ]
    assert any(
        a.message == "OCPP 2.0.1 GetVariables rejected (getVariableData must be a non-empty list of at most 32 entries)."
        for a in core.alerts
    )

    report = _ws(
        core,
        "evse-1",
        "var-5",
        "NotifyReport",
        {
            "requestId": 9,
            "seqNo": 0,
            "reportData": [
                {**_var("SmartChargingCtrlr", "MaxCurrentA"), "variableAttribute": [{"value": "18.5"}]},
                {**_var("EVSE", "SoCPct"), "variableAttribute": [{"value": "42.5"}]},
            ],
        },
    )
    assert report == [3, "var-5", {}]
    assert any(a.message == "OCPP 2.0.1 NotifyReport received (request 9, 2 variables)." for a in core.alerts)
    report_log = next(entry for entry in core.ocpp_log if entry["action"] == "NotifyReport")
    assert report_log["payload"] == {
        "status": "Accepted",
        "requestId": 9,
        "seqNo": 0,
        "variableCount": 2,
    }

    report_bad = _ws(core, "evse-1", "var-6", "NotifyReport", {})
    assert report_bad == [4, "var-6", "FormationViolation", "requestId must be a non-negative integer", {}]
    assert any(
        a.message == "OCPP 2.0.1 NotifyReport rejected (requestId must be a non-negative integer)."
        for a in core.alerts
    )

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["device_variables"]
    assert summary["reportCount"] == 1
    assert summary["lastReport"]["requestId"] == 9 and summary["lastReport"]["variableCount"] == 2
    assert summary["overrides"] == {"MaxCurrentA": "18.5"}
    assert "MaxCurrentA" in summary["writable"] and "ChargingRateUnit" in summary["readOnly"]


def test_variable_store_isolation_and_handler_fallback() -> None:
    core_a, ev_a = _core_with_evse()
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_variable_store(core_a)
    assert store_a is get_variable_store(core_a) and store_a is not get_variable_store(core_b)

    set_a = _ws(
        core_a,
        "evse-1",
        "var-iso-1",
        "SetVariables",
        {"setVariableData": [_var("SmartChargingCtrlr", "MaxCurrentA", attributeValue="20.0")]},
    )
    assert set_a[0] == 3 and set_a[2]["setVariableResult"][0]["attributeStatus"] == "Accepted"
    assert ev_a.allocated_limit_a == 20.0
    assert store_a.summary("evse-1")["overrides"] == {"MaxCurrentA": "20.0"}
    assert store_a.summary("evse-2")["overrides"] == {}
    assert get_variable_store(core_b).summary("evse-1")["overrides"] == {}

    fetched_a = _ws(
        core_a,
        "evse-1",
        "var-iso-2",
        "GetVariables",
        {"getVariableData": [_var("SmartChargingCtrlr", "MaxCurrentA")]},
    )
    assert fetched_a[2]["getVariableResult"][0]["attributeValue"] == "20.0"
    fetched_other_evse = _ws(
        core_a,
        "evse-2",
        "var-iso-3",
        "GetVariables",
        {"getVariableData": [_var("SmartChargingCtrlr", "MaxCurrentA")]},
    )
    assert fetched_other_evse[2]["getVariableResult"][0]["attributeValue"] == "32.0"

    fetched_b = _ws(
        core_b,
        "evse-1",
        "var-iso-4",
        "GetVariables",
        {"getVariableData": [_var("SmartChargingCtrlr", "MaxCurrentA")]},
    )
    assert fetched_b[2]["getVariableResult"][0]["attributeValue"] == "32.0"
    assert core_b.evses["evse-1"].allocated_limit_a == 32.0

    fallback = json.loads(handle_variable_action("evse-1", "var-x", "NoSuchVariableAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"
