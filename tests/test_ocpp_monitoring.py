"""Tests for OCPP 2.0.1 variable monitoring, thresholds, evaluation and WS integration."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_monitoring as monitoring_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_monitoring import (
    MAX_BATCH,
    MonitoringStore,
    evaluate_monitors,
    get_monitoring_store,
)
from backend.ocpp_ws import process_ocpp_frame


def _spec(
    variable: str = "CurrentA",
    mtype: str = "UpperThreshold",
    values: Any = None,
    severity: Any = 5,
    component: str = "EVSE",
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "component": {"name": component},
        "variable": {"name": variable},
        "type": mtype,
        "severity": severity,
    }
    if values is not None:
        data["values"] = values
    data.update(extra)
    return data


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_set_monitoring_validation_capacity_and_update(monkeypatch: pytest.MonkeyPatch) -> None:
    store = MonitoringStore()
    ok, error, results = store.set_monitoring(
        "evse-1",
        {"setMonitoringData": [
            _spec("CurrentA", "UpperThreshold", [25.0]),
            _spec("SoCPct", "LowerThreshold", [30.0], severity=7),
        ]},
        now_ts=1_800_000_000.0,
    )
    assert ok and error == "" and len(results) == 2
    assert [item["status"] for item in results] == ["Accepted", "Accepted"]
    assert [item["id"] for item in results] == [1, 2]
    assert results[0]["component"] == {"name": "EVSE"} and results[0]["variable"] == {"name": "CurrentA"}
    assert results[1]["severity"] == 7

    duplicate = store.set_monitoring("evse-1", {"setMonitoringData": [_spec("CurrentA", "UpperThreshold", [25.0])]})
    assert duplicate[0] and duplicate[2][0]["status"] == "Duplicate" and duplicate[2][0]["id"] == 0

    updated = store.set_monitoring(
        "evse-1",
        {"setMonitoringData": [_spec("CurrentA", "UpperThreshold", [27.5], severity=8, id=1)]},
        now_ts=1_800_000_005.0,
    )
    assert updated[0] and updated[2][0]["status"] == "Accepted" and updated[2][0]["id"] == 1
    summary = store.summary("evse-1")
    assert summary["count"] == 2
    monitor = next(item for item in summary["monitors"] if item["id"] == 1)
    assert monitor["severity"] == 8 and monitor["values"] == [27.5]
    assert monitor["updatedAt"] != monitor["createdAt"]

    unknown_id = store.set_monitoring("evse-1", {"setMonitoringData": [_spec("CurrentA", "UpperThreshold", [10.0], id=999)]})
    assert unknown_id[2][0]["status"] == "Rejected" and unknown_id[2][0]["id"] == 999

    bad_cases: list[tuple[Any, str]] = [
        ("not-a-dict", "Rejected"),
        (_spec(component="") , "UnknownComponent"),
        ({k: v for k, v in _spec().items() if k != "component"}, "UnknownComponent"),
        (_spec(component="EVSE\x01"), "UnknownComponent"),
        (_spec("NotAKnownVariable"), "UnknownVariable"),
        ({k: v for k, v in _spec().items() if k != "variable"}, "UnknownVariable"),
        (_spec(mtype="Bogus"), "UnsupportedMonitorType"),
        (_spec(severity=-1), "Rejected"),
        (_spec(severity=10), "Rejected"),
        (_spec(severity=True), "Rejected"),
        (_spec(severity="5"), "Rejected"),
        (_spec(values=None), "Rejected"),
        (_spec(values="bad"), "Rejected"),
        (_spec(values=[1, 2, 3, 4]), "Rejected"),
        (_spec(values=[True]), "Rejected"),
        (_spec(values=[float("nan")]), "Rejected"),
        (_spec(values=[float("inf")]), "Rejected"),
        (_spec(values=["1"]), "Rejected"),
        (_spec("PowerKW", "Delta", [-1.0]), "Rejected"),
        (_spec("PowerKW", "Periodic", [0]), "Rejected"),
        (_spec(id=0), "Rejected"),
        (_spec(id=-2), "Rejected"),
        (_spec(id=True), "Rejected"),
    ]
    for bad, expected in bad_cases:
        ok_bad, _err, bad_results = store.set_monitoring("evse-3", {"setMonitoringData": [bad]})
        assert ok_bad is True and len(bad_results) == 1, bad
        assert bad_results[0]["status"] == expected, bad
    assert store.summary("evse-3")["count"] == 0

    bad_payloads: list[Any] = ["not-a-dict", {}, {"setMonitoringData": []}, {"setMonitoringData": "x"}]
    for bad_payload in bad_payloads:
        ok_bad, err, bad_results = store.set_monitoring("evse-1", bad_payload)
        assert not ok_bad and err and bad_results == [], bad_payload
    too_many = {"setMonitoringData": [_spec("VoltageV", "OnChange", [], component=f"C{i}") for i in range(MAX_BATCH + 1)]}
    assert store.set_monitoring("evse-1", too_many)[0] is False

    monkeypatch.setattr(monitoring_module, "MAX_MONITORS_PER_EVSE", 2)
    over_capacity = store.set_monitoring("evse-1", {"setMonitoringData": [_spec("CurrentA", "Delta", [1.0])]})
    assert over_capacity[0] and over_capacity[2][0]["status"] == "Rejected"
    fresh = store.set_monitoring("evse-2", {"setMonitoringData": [
        _spec("CurrentA", "Delta", [1.0]),
        _spec("SoCPct", "OnChange"),
    ]})
    assert [item["status"] for item in fresh[2]] == ["Accepted", "Accepted"]
    third = store.set_monitoring("evse-2", {"setMonitoringData": [_spec("PowerKW", "UpperThreshold", [5.0])]})
    assert third[2][0]["status"] == "Rejected"
    assert store.summary("evse-2")["count"] == 2


def test_clear_monitoring_report_filters_and_summary() -> None:
    store = MonitoringStore()
    ok, _, results = store.set_monitoring("evse-1", {"setMonitoringData": [
        _spec("CurrentA", "UpperThreshold", [25.0]),
        _spec("CurrentA", "LowerThreshold", [5.0]),
        _spec("SoCPct", "Delta", [5.0]),
    ]})
    assert ok and [item["id"] for item in results] == [1, 2, 3]
    summary = store.summary("evse-1")
    assert summary["count"] == 3 and summary["triggered"] == 0
    assert summary["monitors"][0]["lastValue"] is None and summary["monitors"][0]["triggers"] == 0

    ok, err, report = store.report("evse-1")
    assert ok and err == "" and report["status"] == "Accepted" and len(report["monitoringData"]) == 3
    ok, _, filtered = store.report("evse-1", {"requestId": 42, "monitoringCriteria": ["UpperThreshold"]})
    assert ok and filtered["requestId"] == 42 and filtered["status"] == "Accepted"
    assert [item["id"] for item in filtered["monitoringData"]] == [1]
    ok, _, string_criteria = store.report("evse-1", {"monitoringCriteria": "Delta"})
    assert ok and string_criteria["status"] == "Accepted" and len(string_criteria["monitoringData"]) == 1
    ok, _, by_var = store.report("evse-1", {"componentVariable": [{"component": {"name": "EVSE"}, "variable": {"name": "SoCPct"}}]})
    assert ok and [item["id"] for item in by_var["monitoringData"]] == [3]
    ok, _, current_only = store.report("evse-1", {"componentVariable": [{"variable": {"name": "CurrentA"}}]})
    assert ok and [item["id"] for item in current_only["monitoringData"]] == [1, 2]
    ok, _, all_component = store.report("evse-1", {"componentVariable": [{"component": {"name": "EVSE"}}]})
    assert ok and len(all_component["monitoringData"]) == 3
    ok, _, empty = store.report("evse-1", {"componentVariable": [{"variable": {"name": "VoltageV"}}]})
    assert ok and empty["status"] == "EmptyResultSet" and empty["monitoringData"] == []
    ok, _, empty_report = store.report("evse-2")
    assert ok and empty_report["status"] == "EmptyResultSet"

    bad_reports: list[Any] = [
        "not-a-dict",
        {"monitoringCriteria": []},
        {"monitoringCriteria": ["Bogus"]},
        {"monitoringCriteria": 5},
        {"componentVariable": "x"},
        {"componentVariable": []},
        {"componentVariable": [{"component": 5}]},
        {"componentVariable": [{"variable": {"name": ""}}]},
    ]
    for bad_report in bad_reports:
        ok_bad, err, data = store.report("evse-1", bad_report)
        assert not ok_bad and err and data == {}, bad_report

    bad_clears: list[Any] = ["not-a-dict", {}, {"id": []}, {"id": "1"}, {"id": [1] * (MAX_BATCH + 1)}]
    for bad_clear in bad_clears:
        ok_bad, err, cleared = store.clear_monitoring("evse-1", bad_clear)
        assert not ok_bad and err and cleared == [], bad_clear
    ok, _, cleared = store.clear_monitoring("evse-1", {"id": [1, 99, "x", True, 0]})
    assert ok and cleared == [
        {"id": 1, "status": "Accepted"},
        {"id": 99, "status": "NotFound"},
        {"id": 0, "status": "Rejected"},
        {"id": 0, "status": "Rejected"},
        {"id": 0, "status": "Rejected"},
    ]
    assert store.summary("evse-1")["count"] == 2
    assert store.clear_monitoring("evse-1", {"id": [1]})[2] == [{"id": 1, "status": "NotFound"}]
    assert store.summary("evse-2")["count"] == 0


def test_monitor_evaluation_thresholds_delta_periodic_and_cooldown() -> None:
    core = ControlCoreState(db_path=":memory:")
    store = get_monitoring_store(core)
    ok, _, results = store.set_monitoring("evse-1", {"setMonitoringData": [
        _spec("CurrentA", "UpperThreshold", [20.0]),
        _spec("SoCPct", "LowerThreshold", [30.0]),
        _spec("CurrentA", "Delta", [5.0]),
        _spec("MaxCurrentA", "OnChange"),
        _spec("SoCPct", "Periodic", [60.0]),
    ]}, now_ts=1000.0)
    assert ok and all(item["status"] == "Accepted" for item in results)

    fired = evaluate_monitors(core, "evse-1", {"CurrentA": 15.0, "SoCPct": 45.0, "MaxCurrentA": 32.0}, now_ts=1000.5)
    assert [item["id"] for item in fired] == [5]
    assert any("OCPP 2.0.1 monitor 5 triggered: SoCPct 45.00 (Periodic)." in alert.message for alert in core.alerts)
    alerts_after_first = len(core.alerts)
    assert store.summary("evse-1")["triggered"] == 1

    assert store.evaluate("evse-1", {"SoCPct": 45.0}, now_ts=1000.6) == []
    fired = evaluate_monitors(core, "evse-1", {"CurrentA": 22.0, "SoCPct": 25.0, "MaxCurrentA": 24.0}, now_ts=1001.0)
    assert [item["id"] for item in fired] == [1, 2, 3, 4]
    assert len(core.alerts) == alerts_after_first + 4
    messages = [alert.message for alert in core.alerts]
    assert "OCPP 2.0.1 monitor 1 triggered: CurrentA 22.00 (UpperThreshold)." in messages
    assert "OCPP 2.0.1 monitor 2 triggered: SoCPct 25.00 (LowerThreshold)." in messages
    assert "OCPP 2.0.1 monitor 3 triggered: CurrentA 22.00 (Delta)." in messages
    assert "OCPP 2.0.1 monitor 4 triggered: MaxCurrentA 24.00 (OnChange)." in messages

    # Within the 30 s cooldown the same breach does not raise another alert,
    # while Delta and OnChange are quiet once the value settles.
    assert evaluate_monitors(core, "evse-1", {"CurrentA": 22.0, "SoCPct": 25.0, "MaxCurrentA": 24.0}, now_ts=1002.0) == []

    fired = evaluate_monitors(core, "evse-1", {"CurrentA": 28.0, "SoCPct": 35.0, "MaxCurrentA": 24.0}, now_ts=1032.0)
    assert [item["id"] for item in fired] == [1, 3]

    # Periodic fires once its 60 s period has elapsed (and cooldown passed).
    fired = evaluate_monitors(core, "evse-1", {"SoCPct": 45.0}, now_ts=1100.0)
    assert [item["id"] for item in fired] == [5]
    assert "OCPP 2.0.1 monitor 5 triggered: SoCPct 45.00 (Periodic)." in [alert.message for alert in core.alerts[-1:]]

    summary = store.summary("evse-1")
    triggers = {item["id"]: item["triggers"] for item in summary["monitors"]}
    assert triggers == {1: 2, 2: 1, 3: 2, 4: 1, 5: 2}
    assert summary["triggered"] == 3
    monitor_one = next(item for item in summary["monitors"] if item["id"] == 1)
    assert monitor_one["lastValue"] == 28.0 and monitor_one["lastTriggeredAt"] is not None
    assert monitor_one["triggered"] is True

    # Non-numeric, boolean and NaN readings are ignored without raising.
    assert store.evaluate("evse-1", {"CurrentA": "fast"}, now_ts=2000.0) == []
    assert store.evaluate("evse-1", {"CurrentA": True}, now_ts=2000.0) == []
    assert store.evaluate("evse-1", {"CurrentA": float("nan")}, now_ts=2000.0) == []
    assert store.evaluate("evse-2", {"CurrentA": 99.0}, now_ts=2000.0) == []


def test_ws_monitoring_actions_meter_values_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    invalid = _ws(core, "evse-1", "mon-1", "SetVariableMonitoring", {})
    assert invalid[0] == 4 and invalid[2] == "FormationViolation"
    assert any("SetVariableMonitoring rejected (setMonitoringData must be a non-empty list)." in a.message for a in core.alerts)

    reply = _ws(core, "evse-1", "mon-2", "SetVariableMonitoring", {
        "setMonitoringData": [_spec("CurrentA", "UpperThreshold", [20.0])],
    })
    assert reply[0] == 3 and reply[2]["setMonitoringResult"][0]["status"] == "Accepted"
    assert reply[2]["setMonitoringResult"][0]["id"] == 1
    assert any("SetVariableMonitoring accepted (1 monitors)." in a.message for a in core.alerts)
    assert any(entry["action"] == "SetVariableMonitoring" and entry["payload"]["accepted"] == 1 for entry in core.ocpp_log)

    duplicate = _ws(core, "evse-1", "mon-3", "SetVariableMonitoring", {
        "setMonitoringData": [_spec("CurrentA", "UpperThreshold", [20.0])],
    })
    assert duplicate[2]["setMonitoringResult"][0]["status"] == "Duplicate"
    assert any("SetVariableMonitoring rejected (Duplicate)." in a.message for a in core.alerts)

    meter = _ws(core, "evse-1", "mon-4", "MeterValues", {
        "meterValue": [{"sampledValue": [{"measurand": "Current.Import", "value": "26.5"}]}],
    })
    assert meter == [3, "mon-4", {}]
    assert any("monitor 1 triggered: CurrentA 26.50 (UpperThreshold)." in a.message for a in core.alerts)

    report = _ws(core, "evse-1", "mon-5", "GetMonitoringReport", {"requestId": 9})
    assert report[0] == 3 and report[2]["status"] == "Accepted" and report[2]["requestId"] == 9
    assert len(report[2]["monitoringData"]) == 1
    empty = _ws(core, "evse-1", "mon-6", "GetMonitoringReport", {"monitoringCriteria": ["LowerThreshold"]})
    assert empty[2]["status"] == "EmptyResultSet" and empty[2]["monitoringData"] == []
    bad_report = _ws(core, "evse-1", "mon-7", "GetMonitoringReport", {"monitoringCriteria": ["Bogus"]})
    assert bad_report[0] == 4 and bad_report[2] == "FormationViolation"

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    assert model["monitors"]["count"] == 1 and model["monitors"]["triggered"] == 1
    monitor = model["monitors"]["monitors"][0]
    assert monitor["variable"] == {"name": "CurrentA"} and monitor["type"] == "UpperThreshold"
    assert monitor["triggers"] == 1 and monitor["lastValue"] == 26.5

    cleared = _ws(core, "evse-1", "mon-8", "ClearVariableMonitoring", {"id": [1, 99]})
    assert cleared[0] == 3
    assert cleared[2]["clearMonitoringResult"] == [
        {"id": 1, "status": "Accepted"},
        {"id": 99, "status": "NotFound"},
    ]
    again = _ws(core, "evse-1", "mon-9", "ClearVariableMonitoring", {"id": [1]})
    assert again[2]["clearMonitoringResult"] == [{"id": 1, "status": "NotFound"}]
    bad_clear = _ws(core, "evse-1", "mon-10", "ClearVariableMonitoring", {})
    assert bad_clear[0] == 4 and bad_clear[2] == "FormationViolation"
    alerts_before = len(core.alerts)
    _ws(core, "evse-1", "mon-11", "MeterValues", {
        "meterValue": [{"sampledValue": [{"measurand": "Current.Import", "value": "30.0"}]}],
    })
    assert len(core.alerts) == alerts_before


def test_monitoring_mixed_batch_and_store_isolation() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_monitoring_store(core_a)
    store_b = get_monitoring_store(core_b)
    assert store_a is get_monitoring_store(core_a) and store_a is not store_b

    ok, _, results = store_a.set_monitoring("evse-1", {"setMonitoringData": [
        _spec("VoltageV", "UpperThreshold", [420.0]),
        _spec("FrequencyHz", "LowerThreshold", [49.5]),
        _spec("VoltageV", "UpperThreshold", [420.0]),
        _spec("Nope", "UpperThreshold", [1.0]),
        {**_spec(), "component": {}},
    ]})
    assert ok
    assert [item["status"] for item in results] == [
        "Accepted",
        "Accepted",
        "Duplicate",
        "UnknownVariable",
        "UnknownComponent",
    ]
    assert store_a.summary("evse-1")["count"] == 2
    assert store_a.summary("evse-2")["count"] == 0
    assert store_b.summary("evse-1")["count"] == 0

    fired = evaluate_monitors(core_a, "evse-1", {"VoltageV": 425.0, "FrequencyHz": 49.2}, now_ts=500.0)
    assert [item["id"] for item in fired] == [1, 2]
    assert len(core_a.alerts) == 2
    assert evaluate_monitors(core_b, "evse-1", {"VoltageV": 425.0, "FrequencyHz": 49.2}, now_ts=500.0) == []
    assert core_b.alerts == []
