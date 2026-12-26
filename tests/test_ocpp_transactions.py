"""Tests for OCPP 2.0.1 remote transaction control, metadata bounds and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_transactions as transactions_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_auth import get_auth_store
from backend.ocpp_reservation import get_reservation_store
from backend.ocpp_transactions import (
    TransactionRegistry,
    get_transaction_registry,
    note_transaction_end,
    note_transaction_start,
)
from backend.ocpp_ws import process_ocpp_frame

BASE_TS = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _start_payload(
    remote_start_id: Any = 1,
    token: Any = "RFID-1",
    token_type: str = "ISO14443",
    include_token: bool = True,
) -> dict[str, Any]:
    data: dict[str, Any] = {"remoteStartId": remote_start_id}
    if include_token:
        data["idToken"] = {"idToken": token, "type": token_type}
    return data


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def _auth_entry(token: str, status: str = "Accepted", expiry: str | None = None) -> dict[str, Any]:
    info: dict[str, Any] = {"status": status}
    if expiry is not None:
        info["cacheExpiryDateTime"] = expiry
    return {"idToken": {"idToken": token, "type": "ISO14443"}, "idTokenInfo": info}


def test_registry_start_validation_auth_reservation_and_stop() -> None:
    core = ControlCoreState(db_path=":memory:")
    registry = TransactionRegistry()
    bad_payloads: list[Any] = [
        "not-an-object",
        {},
        _start_payload(0),
        _start_payload(-3),
        _start_payload("1"),
        _start_payload(True),
        _start_payload(1.5),
        _start_payload(2_147_483_648),
        _start_payload(include_token=False),
        _start_payload(token=""),
        _start_payload(token="X" * 65),
        _start_payload(token="TAG\x01"),
        _start_payload(token="TAG\x7f"),
    ]
    for payload in bad_payloads:
        status, record, reason = registry.start("evse-1", payload, core, now_ts=BASE_TS)
        assert status == "Rejected" and record is None and reason, payload
    assert registry.summary("evse-1")["history"] == []
    assert not core.evses["evse-1"].connected_vehicle

    # A local authorization list blocks invalid/blocked tokens and only lets Accepted through.
    auth_store = get_auth_store(core)
    status, _detail = auth_store.send_local_list(
        {"version": 1, "updateType": "Full", "localAuthorizationList": [
            _auth_entry("RFID-1", "Accepted"),
            _auth_entry("RFID-2", "Accepted"),
            _auth_entry("RFID-BLOCKED", "Blocked"),
        ]},
    )
    assert status == "Accepted"
    blocked = registry.start("evse-1", _start_payload(1, "RFID-BLOCKED"), core, now_ts=BASE_TS)
    assert blocked[0] == "Rejected" and blocked[2] == "authorization status Blocked"
    missing = registry.start("evse-1", _start_payload(1, "RFID-UNKNOWN"), core, now_ts=BASE_TS)
    assert missing[0] == "Rejected" and missing[2] == "authorization status Invalid"

    started = registry.start("evse-1", _start_payload(1, "RFID-1"), core, now_ts=BASE_TS)
    assert started[0] == "Accepted" and started[1] is not None and started[2] == ""
    record = started[1]
    assert record["transactionId"] == 1 and record["remoteStartId"] == 1
    assert record["token"] == "RFID-1" and record["status"] == "Active"
    assert record["startedAt"] == _iso(BASE_TS) and record["endedAt"] is None
    assert record["reservationConsumed"] is False
    assert core.evses["evse-1"].connected_vehicle

    # remoteStartId is unique across the registry, and an occupied connector cannot start again.
    duplicate = registry.start("evse-2", _start_payload(1, "RFID-1"), core, now_ts=BASE_TS)
    assert duplicate[0] == "Rejected" and duplicate[2] == "duplicate remoteStartId"
    occupied = registry.start("evse-1", _start_payload(2, "RFID-1"), core, now_ts=BASE_TS)
    assert occupied[0] == "Rejected" and occupied[2] == "connector already occupied"

    # A reservation for another token blocks the start; the matching token consumes it.
    reservations = get_reservation_store(core)
    ok, hold, _reason = reservations.reserve(
        "evse-2",
        {
            "reservationId": 9,
            "connectorId": 1,
            "idToken": {"idToken": "RFID-2", "type": "ISO14443"},
            "expiryDateTime": _iso(BASE_TS + 3600.0),
        },
        now_ts=BASE_TS,
    )
    assert ok == "Accepted" and hold is not None
    wrong = registry.start("evse-2", _start_payload(2, "RFID-1"), core, now_ts=BASE_TS)
    assert wrong[0] == "Rejected" and wrong[2] == "connector reserved for another token"
    assert reservations.summary("evse-2", now_ts=BASE_TS)["active"] == 1
    reserved = registry.start("evse-2", _start_payload(3.0, "RFID-2"), core, now_ts=BASE_TS)
    assert reserved[0] == "Accepted" and reserved[1] is not None
    assert reserved[1]["transactionId"] == 1 and reserved[1]["remoteStartId"] == 3
    assert reserved[1]["reservationConsumed"] is True
    assert reservations.summary("evse-2", now_ts=BASE_TS)["active"] == 0
    assert core.evses["evse-2"].connected_vehicle

    stopped = registry.stop("evse-1", {"transactionId": 1}, core, now_ts=BASE_TS + 60.0)
    assert stopped[0] == "Accepted" and stopped[1] is not None and stopped[2] == ""
    assert stopped[1]["status"] == "Ended" and stopped[1]["endedAt"] == _iso(BASE_TS + 60.0)
    assert not core.evses["evse-1"].connected_vehicle
    again = registry.stop("evse-1", {"transactionId": 1}, core, now_ts=BASE_TS + 90.0)
    assert again[0] == "Rejected" and again[2] == "transaction already ended"

    bad_stops: list[Any] = [
        "not-an-object",
        {},
        {"transactionId": 0},
        {"transactionId": True},
        {"transactionId": "1"},
        {"transactionId": 1.5},
        {"transactionId": 99},
    ]
    for payload in bad_stops:
        status, rec, reason = registry.stop("evse-1", payload, core, now_ts=BASE_TS + 100.0)
        assert status == "Rejected" and rec is None and reason, payload
    empty_evse = registry.stop("evse-3", {"transactionId": 1}, core, now_ts=BASE_TS + 100.0)
    assert empty_evse[0] == "Rejected" and empty_evse[2] == "unknown transaction"

    # After stopping, the connector is free and gets the next monotonic transaction id.
    restarted = registry.start("evse-1", _start_payload(4, "RFID-1"), core, now_ts=BASE_TS + 120.0)
    assert restarted[0] == "Accepted" and restarted[1] is not None
    assert restarted[1]["transactionId"] == 2


def test_ws_request_actions_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    started = _ws(core, "evse-1", "tx-1", "RequestStartTransaction", _start_payload(7, "RFID-1"))
    assert started == [3, "tx-1", {"status": "Accepted", "transactionId": 1}]
    assert core.evses["evse-1"].connected_vehicle
    assert any(
        "OCPP 2.0.1 RequestStartTransaction accepted (transaction 1, token RFID-1)." in alert.message
        for alert in core.alerts
    )
    log_entry = next(entry for entry in core.ocpp_log if entry["action"] == "RequestStartTransaction")
    assert log_entry["payload"] == {
        "status": "Accepted",
        "reason": "",
        "remoteStartId": 7,
        "transactionId": 1,
        "token": "RFID-1",
    }

    duplicate = _ws(core, "evse-2", "tx-2", "RequestStartTransaction", _start_payload(7, "RFID-1"))
    assert duplicate[0] == 3 and duplicate[1] == "tx-2"
    assert duplicate[2] == {"status": "Rejected"}
    assert any("OCPP 2.0.1 RequestStartTransaction rejected (duplicate remoteStartId)." in a.message for a in core.alerts)

    stopped = _ws(core, "evse-1", "tx-3", "RequestStopTransaction", {"transactionId": 1})
    assert stopped == [3, "tx-3", {"status": "Accepted"}]
    assert not core.evses["evse-1"].connected_vehicle
    assert any("OCPP 2.0.1 RequestStopTransaction accepted (transaction 1)." in a.message for a in core.alerts)
    stop_log = next(entry for entry in core.ocpp_log if entry["action"] == "RequestStopTransaction")
    assert stop_log["payload"] == {"status": "Accepted", "reason": "", "transactionId": 1}

    stop_again = _ws(core, "evse-1", "tx-4", "RequestStopTransaction", {"transactionId": 1})
    assert stop_again[2] == {"status": "Rejected"}
    assert any("OCPP 2.0.1 RequestStopTransaction rejected (transaction already ended)." in a.message for a in core.alerts)

    active = _ws(core, "evse-1", "tx-5", "RequestStartTransaction", _start_payload(8, "RFID-2"))
    assert active[2] == {"status": "Accepted", "transactionId": 2}
    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["transactions"]
    assert summary["active"] == 1 and summary["transaction"]["transactionId"] == 2
    assert summary["transaction"]["remoteStartId"] == 8 and summary["transaction"]["token"] == "RFID-2"
    assert [item["transactionId"] for item in summary["history"]] == [1, 2]
    assert summary["history"][0]["status"] == "Ended" and summary["history"][1]["status"] == "Active"


def test_ws_request_actions_reject_blocked_malformed_and_unknown() -> None:
    core = ControlCoreState(db_path=":memory:")
    auth_store = get_auth_store(core)
    status, _ = auth_store.send_local_list(
        {"version": 1, "updateType": "Full", "localAuthorizationList": [_auth_entry("RFID-BLOCKED", "Blocked")]}
    )
    assert status == "Accepted"
    blocked = _ws(core, "evse-1", "r-1", "RequestStartTransaction", _start_payload(1, "RFID-BLOCKED"))
    assert blocked == [3, "r-1", {"status": "Rejected"}]
    assert any(
        "OCPP 2.0.1 RequestStartTransaction rejected (authorization status Blocked)." in a.message
        for a in core.alerts
    )
    assert get_transaction_registry(core).summary("evse-1")["history"] == []
    assert not core.evses["evse-1"].connected_vehicle

    bad_starts: list[Any] = ["not-an-object", {}, _start_payload("x"), {"remoteStartId": 2}]
    for index, payload in enumerate(bad_starts):
        uid = f"r-2-{index}"
        reply = _ws(core, "evse-1", uid, "RequestStartTransaction", payload)
        assert reply[0] == 3 and reply[1] == uid and reply[2] == {"status": "Rejected"}, payload
    bad_stops: list[Any] = ["not-an-object", {}, {"transactionId": "1"}, {"transactionId": 1}]
    for index, payload in enumerate(bad_stops):
        reply = _ws(core, "evse-1", f"r-3-{index}", "RequestStopTransaction", payload)
        assert reply[0] == 3 and reply[2] == {"status": "Rejected"}, payload

    unknown = _ws(core, "evse-1", "r-4", "NoSuchAction", {})
    assert unknown[0] == 4 and unknown[2] == "NotImplemented"


def test_transaction_event_frames_sync_registry_and_reservations() -> None:
    core = ControlCoreState(db_path=":memory:")
    registry = get_transaction_registry(core)
    started = _ws(
        core,
        "evse-1",
        "te-1",
        "TransactionEvent",
        {"eventType": "Started", "idToken": {"idToken": "RFID-1", "type": "ISO14443"}},
    )
    assert started[0] == 3 and started[2]["idTokenInfo"] == {"status": "Accepted"}
    summary = registry.summary("evse-1")
    assert summary["active"] == 1 and summary["transaction"]["transactionId"] == 1
    assert summary["transaction"]["remoteStartId"] is None and summary["transaction"]["token"] == "RFID-1"
    assert core.evses["evse-1"].connected_vehicle

    # A repeated Started for the same active token keeps the same transaction.
    same = _ws(
        core,
        "evse-1",
        "te-2",
        "TransactionEvent",
        {"eventType": "Started", "idToken": {"idToken": "RFID-1", "type": "ISO14443"}},
    )
    assert same[0] == 3 and registry.summary("evse-1")["transaction"]["transactionId"] == 1
    assert len(registry.summary("evse-1")["history"]) == 1

    # Updated frames do not disturb the active record; a different token starts a new transaction.
    _ws(
        core,
        "evse-1",
        "te-3",
        "TransactionEvent",
        {"eventType": "Updated", "idToken": {"idToken": "RFID-1", "type": "ISO14443"}},
    )
    assert registry.summary("evse-1")["transaction"]["transactionId"] == 1
    switched = _ws(
        core,
        "evse-1",
        "te-4",
        "TransactionEvent",
        {"eventType": "Started", "idToken": {"idToken": "RFID-2", "type": "ISO14443"}},
    )
    assert switched[0] == 3
    summary = registry.summary("evse-1")
    assert summary["active"] == 1 and summary["transaction"]["transactionId"] == 2
    assert [item["transactionId"] for item in summary["history"]] == [1, 2]
    assert summary["history"][0]["status"] == "Ended" and summary["history"][1]["status"] == "Active"

    ended = _ws(core, "evse-1", "te-5", "TransactionEvent", {"eventType": "Ended"})
    assert ended[0] == 3 and ended[2]["totalCost"] == 0.0
    summary = registry.summary("evse-1")
    assert summary["active"] == 0 and summary["transaction"] is None
    assert summary["history"][-1]["status"] == "Ended" and not core.evses["evse-1"].connected_vehicle

    # A connector reserved for another token rejects Started before recording a transaction.
    ok, hold, _ = get_reservation_store(core).reserve(
        "evse-1",
        {
            "reservationId": 5,
            "connectorId": 1,
            "idToken": {"idToken": "RFID-3", "type": "ISO14443"},
            "expiryDateTime": _iso(BASE_TS + 3600.0),
        },
        now_ts=BASE_TS,
    )
    assert ok == "Accepted" and hold is not None
    blocked = _ws(
        core,
        "evse-1",
        "te-6",
        "TransactionEvent",
        {"eventType": "Started", "idToken": {"idToken": "RFID-2", "type": "ISO14443"}},
    )
    assert blocked[2]["idTokenInfo"] == {"status": "NotAtThisTime"}
    assert registry.summary("evse-1")["active"] == 0
    assert [item["transactionId"] for item in registry.summary("evse-1")["history"]] == [1, 2]


def test_registry_isolation_and_pruning(monkeypatch: pytest.MonkeyPatch) -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    registry_a = get_transaction_registry(core_a)
    assert registry_a is get_transaction_registry(core_a) and registry_a is not get_transaction_registry(core_b)

    first = note_transaction_start(core_a, "evse-1", "RFID-1", now_ts=BASE_TS)
    assert first is not None and first["transactionId"] == 1
    assert note_transaction_start(core_a, "evse-1", "RFID-1", now_ts=BASE_TS + 5.0) == first
    assert registry_a.summary("evse-1")["active"] == 1
    assert get_transaction_registry(core_b).summary("evse-1")["history"] == []
    assert registry_a.summary("evse-2")["history"] == []

    core_b.evses["evse-1"].connected_vehicle = False
    same_remote_b = get_transaction_registry(core_b).start(
        "evse-1", _start_payload(5, "RFID-9"), core_b, now_ts=BASE_TS
    )
    assert same_remote_b[0] == "Accepted"
    duplicate_b = registry_a.start("evse-2", _start_payload(5, "RFID-9"), core_a, now_ts=BASE_TS)
    assert duplicate_b[0] == "Accepted" and duplicate_b[1] is not None

    ended = note_transaction_end(core_a, "evse-1", now_ts=BASE_TS + 30.0)
    assert len(ended) == 1 and ended[0]["transactionId"] == 1 and ended[0]["status"] == "Ended"
    assert note_transaction_end(core_a, "evse-1", now_ts=BASE_TS + 40.0) == []

    monkeypatch.setattr(transactions_module, "MAX_TRANSACTIONS", 2)
    core_c = ControlCoreState(db_path=":memory:")
    registry_c = get_transaction_registry(core_c)
    for index in range(2):
        started = registry_c.start(
            "evse-1", _start_payload(10 + index, "RFID-1"), core_c, now_ts=BASE_TS + index * 10.0
        )
        assert started[0] == "Accepted"
        stopped = registry_c.stop(
            "evse-1", {"transactionId": index + 1}, core_c, now_ts=BASE_TS + index * 10.0 + 5.0
        )
        assert stopped[0] == "Accepted"
    third = registry_c.start("evse-1", _start_payload(20, "RFID-1"), core_c, now_ts=BASE_TS + 50.0)
    assert third[0] == "Accepted" and third[1] is not None and third[1]["transactionId"] == 3
    history = registry_c.summary("evse-1")["history"]
    assert [item["transactionId"] for item in history] == [2, 3]
