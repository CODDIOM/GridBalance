"""Tests for OCPP 2.0.1 ChangeAvailability validation, history and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_availability as availability_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_availability import (
    AvailabilityStore,
    get_availability_store,
    handle_availability_action,
)
from backend.ocpp_ws import process_ocpp_frame
from shared.models import EVSEStatus

BASE_TS = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_change_availability_validation_and_canonicalization() -> None:
    store = AvailabilityStore()
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, "operationalStatus must be Operative or Inoperative"),
        ({"operationalStatus": ""}, "operationalStatus must be Operative or Inoperative"),
        ({"operationalStatus": 1}, "operationalStatus must be Operative or Inoperative"),
        ({"operationalStatus": "Offline"}, "operationalStatus must be Operative or Inoperative"),
        ({"type": "Bogus"}, "operationalStatus must be Operative or Inoperative"),
        ({"operationalStatus": "Operative", "connectorId": -1}, "connectorId must be an integer between 0 and 16"),
        ({"operationalStatus": "Operative", "connectorId": True}, "connectorId must be an integer between 0 and 16"),
        ({"operationalStatus": "Operative", "connectorId": "1"}, "connectorId must be an integer between 0 and 16"),
        ({"operationalStatus": "Operative", "connectorId": 17}, "connectorId must be an integer between 0 and 16"),
        ({"operationalStatus": "Operative", "evse": "1"}, "evse must be an object"),
        ({"operationalStatus": "Operative", "evse": {}}, "evse.id must be a non-negative integer"),
        ({"operationalStatus": "Operative", "evse": {"id": True}}, "evse.id must be a non-negative integer"),
        ({"operationalStatus": "Operative", "evse": {"id": -1}}, "evse.id must be a non-negative integer"),
        (
            {"operationalStatus": "Operative", "evse": {"id": 1, "connectorId": -1}},
            "evse.connectorId must be an integer between 0 and 16",
        ),
        (
            {"operationalStatus": "Operative", "evse": {"id": 1, "connectorId": 17}},
            "evse.connectorId must be an integer between 0 and 16",
        ),
        (
            {"operationalStatus": "Operative", "evse": {"id": 1, "connectorId": 2}, "connectorId": 1},
            "connectorId does not match evse.connectorId",
        ),
    ]
    for payload, expected_reason in bad_payloads:
        status, record, reason = store.apply("evse-1", payload, now_ts=BASE_TS)
        assert status == "Rejected" and record is None and expected_reason in reason, payload
    assert store.summary("evse-1") == {
        "count": 0,
        "inoperative": 0,
        "connectors": [],
        "last": None,
        "history": [],
    }

    first = store.apply(
        "evse-1",
        {"operationalStatus": "Inoperative", "evse": {"id": 0, "connectorId": 0}},
        now_ts=BASE_TS,
    )
    assert first[0] == "Accepted" and first[2] == "" and first[1] is not None
    assert first[1] == {
        "sequence": 1,
        "connectorId": 0,
        "operationalStatus": "Inoperative",
        "previousStatus": "Operative",
        "changed": True,
        "ocppEvseId": 0,
        "timestamp": _iso(BASE_TS),
    }

    second = store.apply("evse-1", {"type": "INOPERATIVE", "connectorId": 16}, now_ts=BASE_TS + 1.0)
    assert second[0] == "Accepted" and second[1] is not None
    assert second[1]["connectorId"] == 16
    assert second[1]["operationalStatus"] == "Inoperative" and second[1]["ocppEvseId"] is None
    assert second[1]["sequence"] == 2 and second[1]["changed"] is True

    third = store.apply(
        "evse-1",
        {"operationalStatus": "  operative ", "evse": {"id": 1}, "connectorId": 3},
        now_ts=BASE_TS + 2.0,
    )
    assert third[0] == "Accepted" and third[1] is not None
    assert third[1]["connectorId"] == 3 and third[1]["operationalStatus"] == "Operative"
    assert third[1]["changed"] is False and third[1]["ocppEvseId"] == 1

    fourth = store.apply("evse-1", {"operationalStatus": "Operative"}, now_ts=BASE_TS + 3.0)
    assert fourth[0] == "Accepted" and fourth[1] is not None
    assert fourth[1]["connectorId"] == 1 and fourth[1]["changed"] is False


def test_availability_history_bounds_and_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(availability_module, "MAX_HISTORY_PER_EVSE", 2)
    store = AvailabilityStore()
    first = store.apply("evse-1", {"operationalStatus": "Inoperative", "connectorId": 1}, now_ts=BASE_TS)
    second = store.apply("evse-1", {"operationalStatus": "Inoperative", "connectorId": 1}, now_ts=BASE_TS + 1.0)
    third = store.apply("evse-1", {"operationalStatus": "Operative", "connectorId": 2}, now_ts=BASE_TS + 2.0)
    fourth = store.apply("evse-1", {"operationalStatus": "Inoperative", "connectorId": 3}, now_ts=BASE_TS + 3.0)
    assert first[0] == second[0] == third[0] == fourth[0] == "Accepted"
    assert first[1] is not None and first[1]["changed"] is True
    assert second[1] is not None and second[1]["changed"] is False and second[1]["previousStatus"] == "Inoperative"
    assert third[1] is not None and third[1]["changed"] is False and third[1]["previousStatus"] == "Operative"
    assert fourth[1] is not None and fourth[1]["sequence"] == 4

    summary = store.summary("evse-1")
    assert summary["count"] == 2 and summary["inoperative"] == 2
    assert [item["sequence"] for item in summary["history"]] == [4, 3]
    assert summary["last"] is not None and summary["last"]["sequence"] == 4
    assert summary["connectors"] == [
        {"connectorId": 1, "operationalStatus": "Inoperative", "changedAt": _iso(BASE_TS + 1.0)},
        {"connectorId": 2, "operationalStatus": "Operative", "changedAt": _iso(BASE_TS + 2.0)},
        {"connectorId": 3, "operationalStatus": "Inoperative", "changedAt": _iso(BASE_TS + 3.0)},
    ]

    rejected = store.apply("evse-1", {}, now_ts=BASE_TS + 4.0)
    assert rejected[0] == "Rejected" and rejected[1] is None
    assert store.summary("evse-1")["count"] == 2
    fifth = store.apply("evse-1", {"operationalStatus": "Operative", "connectorId": 1}, now_ts=BASE_TS + 5.0)
    assert fifth[0] == "Accepted" and fifth[1] is not None
    assert fifth[1]["sequence"] == 5 and fifth[1]["changed"] is True
    bounded = store.summary("evse-1")
    assert [item["sequence"] for item in bounded["history"]] == [5, 4]
    assert bounded["count"] == 2

    other = store.apply("evse-2", {"operationalStatus": "Inoperative", "connectorId": 1}, now_ts=BASE_TS + 6.0)
    assert other[0] == "Accepted" and other[1] is not None and other[1]["sequence"] == 1
    assert store.summary("evse-2")["inoperative"] == 1
    assert store.summary("evse-3") == {
        "count": 0,
        "inoperative": 0,
        "connectors": [],
        "last": None,
        "history": [],
    }


def test_ws_change_availability_alerts_logs_live_state_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    ev = core.evses["evse-1"]
    ev.connected_vehicle = True
    ev.current_a = 10.0
    ev.power_kw = 6.9
    ev.status = EVSEStatus.CHARGING

    inop = _ws(
        core,
        "evse-1",
        "av-1",
        "ChangeAvailability",
        {"operationalStatus": "Inoperative", "evse": {"id": 1, "connectorId": 1}},
    )
    assert inop == [3, "av-1", {"status": "Accepted"}]
    assert ev.status == EVSEStatus.OFFLINE and ev.current_a == 0.0 and ev.power_kw == 0.0
    assert core.last_commands["evse-1"] == {
        "action": "ChangeAvailability",
        "connectorId": 1,
        "operationalStatus": "Inoperative",
    }
    warning_alert = core.alerts[0]
    assert warning_alert.severity == "warning"
    assert warning_alert.message == "OCPP 2.0.1 ChangeAvailability accepted (connector 1 -> Inoperative)."
    first_log = next(entry for entry in core.ocpp_log if entry["action"] == "ChangeAvailability")
    assert first_log["payload"] == {
        "status": "Accepted",
        "sequence": 1,
        "connectorId": 1,
        "operationalStatus": "Inoperative",
        "previousStatus": "Operative",
        "changed": True,
    }

    operative = _ws(core, "evse-1", "av-2", "ChangeAvailability", {"type": "Operative", "connectorId": 1})
    assert operative == [3, "av-2", {"status": "Accepted"}]
    assert ev.status == (EVSEStatus.CHARGING if ev.connected_vehicle else EVSEStatus.IDLE)
    info_alert = core.alerts[0]
    assert info_alert.severity == "info"
    assert info_alert.message == "OCPP 2.0.1 ChangeAvailability accepted (connector 1 -> Operative)."

    connector_two = _ws(
        core,
        "evse-1",
        "av-3",
        "ChangeAvailability",
        {"operationalStatus": "Inoperative", "evse": {"id": 1, "connectorId": 2}},
    )
    assert connector_two == [3, "av-3", {"status": "Accepted"}]
    assert ev.status == (EVSEStatus.CHARGING if ev.connected_vehicle else EVSEStatus.IDLE)

    rejected = _ws(core, "evse-1", "av-4", "ChangeAvailability", {})
    assert rejected == [
        4,
        "av-4",
        "FormationViolation",
        "operationalStatus must be Operative or Inoperative",
        {},
    ]
    rejected_alert = core.alerts[0]
    assert rejected_alert.severity == "warning"
    assert rejected_alert.message == (
        "OCPP 2.0.1 ChangeAvailability rejected (operationalStatus must be Operative or Inoperative)."
    )
    rejected_logs = [
        entry
        for entry in core.ocpp_log
        if entry["action"] == "ChangeAvailability" and entry["payload"].get("status") == "Rejected"
    ]
    assert len(rejected_logs) == 1
    assert rejected_logs[0]["payload"]["reason"] == "operationalStatus must be Operative or Inoperative"

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["availability"]
    assert summary["count"] == 3 and summary["inoperative"] == 1
    assert [item["sequence"] for item in summary["history"]] == [3, 2, 1]
    assert summary["last"]["connectorId"] == 2 and summary["last"]["operationalStatus"] == "Inoperative"
    assert summary["connectors"] == [
        {"connectorId": 1, "operationalStatus": "Operative", "changedAt": summary["connectors"][0]["changedAt"]},
        {"connectorId": 2, "operationalStatus": "Inoperative", "changedAt": summary["connectors"][1]["changedAt"]},
    ]
    assert model["last_command"] == {
        "action": "ChangeAvailability",
        "connectorId": 2,
        "operationalStatus": "Inoperative",
    }


def test_availability_connector_zero_unknown_evse_and_numeric_ordering() -> None:
    core = ControlCoreState(db_path=":memory:")
    ev = core.evses["evse-1"]
    ev.status = EVSEStatus.CHARGING
    ev.current_a = 12.0
    ev.power_kw = 8.2
    ev.connected_vehicle = False

    zero = _ws(core, "evse-1", "av-zero", "ChangeAvailability", {"operationalStatus": "Inoperative"})
    assert zero == [3, "av-zero", {"status": "Accepted"}]
    assert ev.status == EVSEStatus.OFFLINE and ev.current_a == 0.0 and ev.power_kw == 0.0

    _ws(core, "evse-1", "av-c10", "ChangeAvailability", {"operationalStatus": "Inoperative", "connectorId": 10})
    two = _ws(core, "evse-1", "av-c2", "ChangeAvailability", {"operationalStatus": "Inoperative", "connectorId": 2})
    assert two == [3, "av-c2", {"status": "Accepted"}]
    summary = get_availability_store(core).summary("evse-1")
    assert [item["connectorId"] for item in summary["connectors"]] == [1, 2, 10]
    assert summary["inoperative"] == 3

    unknown = _ws(core, "evse-unknown", "av-unknown", "ChangeAvailability", {"operationalStatus": "Inoperative"})
    assert unknown == [3, "av-unknown", {"status": "Accepted"}]
    unknown_summary = get_availability_store(core).summary("evse-unknown")
    assert unknown_summary["count"] == 1 and unknown_summary["inoperative"] == 1
    assert core.last_commands["evse-unknown"]["connectorId"] == 1

    direct = json.loads(
        handle_availability_action(
            "evse-1",
            "av-direct",
            "ChangeAvailability",
            {"type": "Operative", "evse": {"id": 2, "connectorId": 0}},
            core,
        )
    )
    assert direct == [3, "av-direct", {"status": "Accepted"}]
    overview = get_availability_store(core).summary("evse-1")
    assert overview["connectors"][0] == {
        "connectorId": 0,
        "operationalStatus": "Operative",
        "changedAt": overview["connectors"][0]["changedAt"],
    }
    assert ev.status == EVSEStatus.IDLE


def test_availability_store_isolation_and_handler_fallback() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_availability_store(core_a)
    assert store_a is get_availability_store(core_a) and store_a is not get_availability_store(core_b)

    first = _ws(
        core_a,
        "evse-1",
        "av-iso-1",
        "ChangeAvailability",
        {"operationalStatus": "Inoperative", "connectorId": 1},
    )
    assert first == [3, "av-iso-1", {"status": "Accepted"}]
    second = _ws(
        core_a,
        "evse-2",
        "av-iso-2",
        "ChangeAvailability",
        {"operationalStatus": "Inoperative", "connectorId": 1},
    )
    assert second == [3, "av-iso-2", {"status": "Accepted"}]
    assert store_a.summary("evse-1")["count"] == 1 and store_a.summary("evse-2")["count"] == 1
    assert store_a.summary("evse-1")["history"][0]["sequence"] == 1
    assert store_a.summary("evse-2")["history"][0]["sequence"] == 1
    assert get_availability_store(core_b).summary("evse-1") == {
        "count": 0,
        "inoperative": 0,
        "connectors": [],
        "last": None,
        "history": [],
    }

    fallback = json.loads(handle_availability_action("evse-1", "av-x", "NoSuchAvailabilityAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"
    invalid_b = _ws(core_b, "evse-1", "av-iso-3", "ChangeAvailability", {"operationalStatus": "Bogus"})
    assert invalid_b[0] == 4 and invalid_b[2] == "FormationViolation"
    assert store_a.summary("evse-1")["count"] == 1
    assert core_b.alerts[0].message == (
        "OCPP 2.0.1 ChangeAvailability rejected (operationalStatus must be Operative or Inoperative)."
    )
