"""Tests for OCPP 2.0.1 UnlockConnector validation, lock state and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_unlock as unlock_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_transactions import note_transaction_end, note_transaction_start
from backend.ocpp_unlock import (
    UnlockStore,
    get_unlock_store,
    handle_unlock_action,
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


def test_unlock_validation_and_status_transitions() -> None:
    store = UnlockStore()
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, "connectorId must be an integer between 0 and 16"),
        ({"connectorId": -1}, "connectorId must be an integer between 0 and 16"),
        ({"connectorId": 17}, "connectorId must be an integer between 0 and 16"),
        ({"connectorId": True}, "connectorId must be an integer between 0 and 16"),
        ({"connectorId": "1"}, "connectorId must be an integer between 0 and 16"),
        ({"connectorId": 1, "evseId": -1}, "evseId must be a non-negative integer"),
        ({"connectorId": 1, "evseId": True}, "evseId must be a non-negative integer"),
        ({"connectorId": 1, "evseId": "1"}, "evseId must be a non-negative integer"),
        ({"connectorId": 1, "evseId": unlock_module.MAX_ID + 1}, "evseId must be a non-negative integer"),
    ]
    for payload, expected_reason in bad_payloads:
        status, record, reason = store.apply("evse-1", payload, now_ts=BASE_TS)
        assert status == "Invalid" and record is None and expected_reason in reason, payload
    assert store.summary("evse-1") == {
        "count": 0,
        "unlocks": 0,
        "connectors": [],
        "last": None,
        "history": [],
    }

    first = store.apply("evse-1", {"connectorId": 0}, connected=True, now_ts=BASE_TS)
    assert first[0] == "Unlocked" and first[2] == "" and first[1] is not None
    assert first[1] == {
        "sequence": 1,
        "connectorId": 0,
        "evseId": None,
        "status": "Unlocked",
        "previousLock": "Locked",
        "lockState": "Unlocked",
        "changed": True,
        "timestamp": _iso(BASE_TS),
    }

    second = store.apply("evse-1", {"connectorId": 0}, connected=True, now_ts=BASE_TS + 1.0)
    assert second[0] == "Unlocked" and second[1] is not None
    assert second[1]["previousLock"] == "Unlocked" and second[1]["changed"] is False
    assert second[1]["sequence"] == 2

    busy = store.apply("evse-1", {"connectorId": 1}, busy=True, connected=True, now_ts=BASE_TS + 2.0)
    assert busy[0] == "OngoingAuthorizedTransaction" and busy[1] is not None
    assert busy[1]["previousLock"] == "Locked" and busy[1]["lockState"] == "Locked"
    assert busy[1]["changed"] is False and busy[1]["sequence"] == 3

    unknown = store.apply("evse-1", {"connectorId": 2}, busy=True, connected=True, now_ts=BASE_TS + 3.0)
    assert unknown[0] == "UnknownConnector" and unknown[1] is not None
    assert unknown[1]["previousLock"] == "Unknown" and unknown[1]["lockState"] == "Unknown"
    assert unknown[1]["changed"] is False and unknown[1]["sequence"] == 4

    third = store.apply("evse-1", {"connectorId": 1, "evseId": 2}, connected=True, now_ts=BASE_TS + 4.0)
    assert third[0] == "Unlocked" and third[1] is not None
    assert third[1]["evseId"] == 2 and third[1]["previousLock"] == "Locked"
    assert third[1]["changed"] is True and third[1]["sequence"] == 5

    summary = store.summary("evse-1")
    assert summary["count"] == 5 and summary["unlocks"] == 3
    assert summary["connectors"] == [
        {"connectorId": 0, "lockState": "Unlocked"},
        {"connectorId": 1, "lockState": "Unlocked"},
    ]
    assert summary["last"] is not None and summary["last"]["sequence"] == 5
    assert [item["sequence"] for item in summary["history"]] == [5, 4, 3, 2, 1]

    locked_evse = store.apply("evse-2", {"connectorId": 1}, connected=True, now_ts=BASE_TS + 5.0)
    assert locked_evse[1] is not None and locked_evse[1]["previousLock"] == "Locked"
    assert locked_evse[1]["changed"] is True and locked_evse[1]["sequence"] == 1


def test_unlock_history_bounds_and_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(unlock_module, "MAX_HISTORY_PER_EVSE", 2)
    store = UnlockStore()
    first = store.apply("evse-1", {"connectorId": 1}, connected=True, now_ts=BASE_TS)
    second = store.apply("evse-1", {"connectorId": 0}, connected=True, now_ts=BASE_TS + 1.0)
    third = store.apply("evse-1", {"connectorId": 3}, connected=True, now_ts=BASE_TS + 2.0)
    assert first[0] == second[0] == "Unlocked" and third[0] == "UnknownConnector"
    assert first[1] is not None and first[1]["sequence"] == 1 and first[1]["changed"] is True
    assert second[1] is not None and second[1]["sequence"] == 2 and second[1]["changed"] is True
    assert third[1] is not None and third[1]["sequence"] == 3

    summary = store.summary("evse-1")
    assert summary["count"] == 2 and summary["unlocks"] == 1
    assert [item["sequence"] for item in summary["history"]] == [3, 2]
    assert summary["last"] is not None and summary["last"]["sequence"] == 3
    assert summary["connectors"] == [
        {"connectorId": 0, "lockState": "Unlocked"},
        {"connectorId": 1, "lockState": "Unlocked"},
    ]

    rejected = store.apply("evse-1", {}, connected=True, now_ts=BASE_TS + 3.0)
    assert rejected[0] == "Invalid" and rejected[1] is None
    assert store.summary("evse-1")["count"] == 2

    busy = store.apply("evse-1", {"connectorId": 0}, busy=True, connected=False, now_ts=BASE_TS + 4.0)
    assert busy[0] == "OngoingAuthorizedTransaction" and busy[1] is not None
    assert busy[1]["sequence"] == 4
    bounded = store.summary("evse-1")
    assert [item["sequence"] for item in bounded["history"]] == [4, 3]
    assert bounded["count"] == 2 and bounded["unlocks"] == 0

    other = store.apply("evse-2", {"connectorId": 1}, connected=False, now_ts=BASE_TS + 5.0)
    assert other[0] == "Unlocked" and other[1] is not None and other[1]["sequence"] == 1
    assert store.summary("evse-2")["unlocks"] == 1 and store.summary("evse-2")["count"] == 1
    assert store.summary("evse-3") == {
        "count": 0,
        "unlocks": 0,
        "connectors": [],
        "last": None,
        "history": [],
    }


def test_ws_unlock_connector_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    ev = core.evses["evse-1"]
    ev.connected_vehicle = True
    ev.current_a = 10.0
    ev.power_kw = 6.9
    ev.status = EVSEStatus.CHARGING

    unlocked = _ws(core, "evse-1", "ul-1", "UnlockConnector", {"connectorId": 1, "evseId": 0})
    assert unlocked == [3, "ul-1", {"status": "Unlocked"}]
    assert ev.connected_vehicle is True and ev.current_a == 10.0 and ev.status == EVSEStatus.CHARGING
    info_alert = core.alerts[0]
    assert info_alert.severity == "info"
    assert info_alert.message == "OCPP 2.0.1 UnlockConnector unlocked (connector 1)."
    assert core.last_commands["evse-1"] == {"action": "UnlockConnector", "connectorId": 1, "evseId": 0}
    first_log = next(entry for entry in core.ocpp_log if entry["action"] == "UnlockConnector")
    assert first_log["payload"] == {
        "status": "Unlocked",
        "sequence": 1,
        "connectorId": 1,
        "evseId": 0,
        "previousLock": "Locked",
        "lockState": "Unlocked",
        "changed": True,
    }

    note_transaction_start(core, "evse-1", "RFID-1")
    blocked = _ws(core, "evse-1", "ul-2", "UnlockConnector", {"connectorId": 1})
    assert blocked == [3, "ul-2", {"status": "OngoingAuthorizedTransaction"}]
    assert core.last_commands["evse-1"] == {"action": "UnlockConnector", "connectorId": 1, "evseId": None}
    blocked_alert = core.alerts[0]
    assert blocked_alert.severity == "warning"
    assert blocked_alert.message == (
        "OCPP 2.0.1 UnlockConnector blocked (connector 1, ongoing transaction)."
    )
    blocked_log = next(
        entry
        for entry in core.ocpp_log
        if entry["action"] == "UnlockConnector" and entry["payload"].get("status") == "OngoingAuthorizedTransaction"
    )
    assert blocked_log["payload"]["sequence"] == 2 and blocked_log["payload"]["changed"] is False

    note_transaction_end(core, "evse-1")
    after_end = _ws(core, "evse-1", "ul-3", "UnlockConnector", {"connectorId": 1})
    assert after_end == [3, "ul-3", {"status": "Unlocked"}]
    assert core.alerts[0].severity == "info"

    unknown = _ws(core, "evse-1", "ul-4", "UnlockConnector", {"connectorId": 2})
    assert unknown == [3, "ul-4", {"status": "UnknownConnector"}]
    unknown_alert = core.alerts[0]
    assert unknown_alert.severity == "warning"
    assert unknown_alert.message == "OCPP 2.0.1 UnlockConnector rejected (connector 2 unknown)."

    invalid = _ws(core, "evse-1", "ul-5", "UnlockConnector", {})
    assert invalid == [
        4,
        "ul-5",
        "FormationViolation",
        "connectorId must be an integer between 0 and 16",
        {},
    ]
    invalid_alert = core.alerts[0]
    assert invalid_alert.severity == "warning"
    assert invalid_alert.message == (
        "OCPP 2.0.1 UnlockConnector rejected (connectorId must be an integer between 0 and 16)."
    )
    rejected_logs = [
        entry
        for entry in core.ocpp_log
        if entry["action"] == "UnlockConnector" and entry["payload"].get("status") == "Rejected"
    ]
    assert len(rejected_logs) == 1
    assert rejected_logs[0]["payload"]["reason"] == "connectorId must be an integer between 0 and 16"

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["unlocks"]
    assert summary["count"] == 4 and summary["unlocks"] == 2
    assert summary["connectors"] == [{"connectorId": 1, "lockState": "Unlocked"}]
    assert [item["sequence"] for item in summary["history"]] == [4, 3, 2, 1]
    assert summary["last"]["connectorId"] == 2 and summary["last"]["status"] == "UnknownConnector"
    assert model["last_command"] == {
        "action": "UnlockConnector",
        "connectorId": 2,
        "evseId": None,
    }


def test_ws_unlock_transaction_isolation_and_connector_zero() -> None:
    core = ControlCoreState(db_path=":memory:")
    ev1 = core.evses["evse-1"]
    ev2 = core.evses["evse-2"]
    ev1.connected_vehicle = False
    ev2.connected_vehicle = True

    free = _ws(core, "evse-1", "ul-free", "UnlockConnector", {"connectorId": 0})
    assert free == [3, "ul-free", {"status": "Unlocked"}]
    free_log = core.ocpp_log[0]
    assert free_log["payload"]["previousLock"] == "Unlocked" and free_log["payload"]["changed"] is False

    note_transaction_start(core, "evse-2", "RFID-2")
    other_evse = _ws(core, "evse-1", "ul-other", "UnlockConnector", {"connectorId": 0})
    assert other_evse == [3, "ul-other", {"status": "Unlocked"}]

    blocked_one = _ws(core, "evse-2", "ul-b1", "UnlockConnector", {"connectorId": 1, "evseId": 1})
    assert blocked_one == [3, "ul-b1", {"status": "OngoingAuthorizedTransaction"}]
    blocked_zero = _ws(core, "evse-2", "ul-b0", "UnlockConnector", {"connectorId": 0})
    assert blocked_zero == [3, "ul-b0", {"status": "OngoingAuthorizedTransaction"}]

    note_transaction_end(core, "evse-2")
    released = _ws(core, "evse-2", "ul-rel", "UnlockConnector", {"connectorId": 1, "evseId": 1})
    assert released == [3, "ul-rel", {"status": "Unlocked"}]
    released_log = core.ocpp_log[0]
    assert released_log["evse_id"] == "evse-2"
    assert released_log["payload"]["previousLock"] == "Locked"
    assert released_log["payload"]["changed"] is True
    assert released_log["payload"]["evseId"] == 1

    summary = get_unlock_store(core).summary("evse-2")
    assert summary["count"] == 3 and summary["unlocks"] == 1
    assert [item["status"] for item in summary["history"]] == [
        "Unlocked",
        "OngoingAuthorizedTransaction",
        "OngoingAuthorizedTransaction",
    ]
    assert summary["connectors"] == [{"connectorId": 1, "lockState": "Unlocked"}]


def test_unlock_store_isolation_unknown_evse_and_handler_fallback() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_unlock_store(core_a)
    assert store_a is get_unlock_store(core_a) and store_a is not get_unlock_store(core_b)

    first = _ws(core_a, "evse-1", "ul-iso-1", "UnlockConnector", {"connectorId": 1})
    assert first == [3, "ul-iso-1", {"status": "Unlocked"}]
    second = _ws(core_a, "evse-2", "ul-iso-2", "UnlockConnector", {"connectorId": 1})
    assert second == [3, "ul-iso-2", {"status": "Unlocked"}]
    assert store_a.summary("evse-1")["history"][0]["sequence"] == 1
    assert store_a.summary("evse-2")["history"][0]["sequence"] == 1
    assert get_unlock_store(core_b).summary("evse-1") == {
        "count": 0,
        "unlocks": 0,
        "connectors": [],
        "last": None,
        "history": [],
    }

    unknown_evse = _ws(core_a, "evse-unknown", "ul-unknown", "UnlockConnector", {"connectorId": 1})
    assert unknown_evse == [3, "ul-unknown", {"status": "Unlocked"}]
    unknown_summary = store_a.summary("evse-unknown")
    assert unknown_summary["count"] == 1 and unknown_summary["last"]["previousLock"] == "Unlocked"

    direct = json.loads(handle_unlock_action("evse-1", "ul-direct", "UnlockConnector", {"connectorId": 0}, core_a))
    assert direct == [3, "ul-direct", {"status": "Unlocked"}]
    fallback = json.loads(handle_unlock_action("evse-1", "ul-x", "NoSuchUnlockAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"

    invalid_b = _ws(core_b, "evse-1", "ul-iso-3", "UnlockConnector", {"connectorId": 99})
    assert invalid_b[0] == 4 and invalid_b[2] == "FormationViolation"
    assert store_a.summary("evse-1")["count"] == 2
    assert core_b.alerts[0].message == (
        "OCPP 2.0.1 UnlockConnector rejected (connectorId must be an integer between 0 and 16)."
    )
