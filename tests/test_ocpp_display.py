"""Tests for OCPP 2.0.1 display messages, validation, expiry purge and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_display as display_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_display import (
    DisplayMessageStore,
    get_display_store,
    handle_display_action,
)
from backend.ocpp_ws import process_ocpp_frame

BASE_TS = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _message(
    msg_id: Any = 1,
    priority: Any = "NormalCycle",
    state: Any = "Idle",
    fmt: Any = "UTF8",
    content: Any = "Welcome to GridBalance",
    language: Any = "en",
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": msg_id,
        "priority": priority,
        "state": state,
        "message": {"format": fmt, "language": language, "content": content},
    }
    data.update(extra)
    return data


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_set_display_message_validation_replacement_and_capacity(monkeypatch: pytest.MonkeyPatch) -> None:
    store = DisplayMessageStore()
    accepted = store.set_message("evse-1", {"message": _message()}, now_ts=BASE_TS)
    assert accepted[0] == "Accepted" and accepted[2] == ""
    record = accepted[1]
    assert record is not None and record["id"] == 1 and record["priority"] == "NormalCycle"
    assert record["state"] == "Idle" and record["active"] is True
    assert record["message"] == {"format": "UTF8", "language": "en", "content": "Welcome to GridBalance"}
    assert record["startDateTime"] is None and record["endDateTime"] is None
    assert record["transactionId"] is None
    assert record["createdAt"] == _iso(BASE_TS) and record["updatedAt"] == _iso(BASE_TS)

    replaced = store.set_message(
        "evse-1",
        {"message": _message(1, "AlwaysFront", "Charging", "ASCII", "  Updated notice  ", "tr")},
        now_ts=BASE_TS + 30.0,
    )
    assert replaced[0] == "Replaced" and replaced[1] is not None
    assert replaced[1]["createdAt"] == _iso(BASE_TS) and replaced[1]["updatedAt"] == _iso(BASE_TS + 30.0)
    assert replaced[1]["message"] == {"format": "ASCII", "language": "tr", "content": "Updated notice"}
    assert store.summary("evse-1", now_ts=BASE_TS + 30.0)["count"] == 1

    defaults = store.set_message("evse-2", {"message": {"id": 2, "priority": "InFront", "message": {"content": "Hi"}}})
    assert defaults[0] == "Accepted" and defaults[1] is not None
    assert defaults[1]["state"] == "Charging"
    assert defaults[1]["message"] == {"format": "UTF8", "language": "en", "content": "Hi"}

    bad_cases: list[tuple[Any, str]] = [
        ("not-an-object", "Rejected"),
        ({}, "Rejected"),
        ({"message": "text"}, "Rejected"),
        ({"message": {**_message(), "id": 0}}, "Rejected"),
        ({"message": {**_message(), "id": -2}}, "Rejected"),
        ({"message": {**_message(), "id": True}}, "Rejected"),
        ({"message": {**_message(), "id": "7"}}, "Rejected"),
        ({"message": {**_message(), "id": 2_147_483_648}}, "Rejected"),
        ({"message": {**_message(priority="Urgent")}}, "NotSupportedPriority"),
        ({"message": {k: v for k, v in _message().items() if k != "priority"}}, "NotSupportedPriority"),
        ({"message": {**_message(state="Sleeping")}}, "NotSupportedState"),
        ({"message": {**_message(fmt="PDF")}}, "NotSupportedMessageFormat"),
        ({"message": {**_message(language="e")}}, "Rejected"),
        ({"message": {**_message(language="en-TOOLONGLANGUAGE")}}, "Rejected"),
        ({"message": {**_message(language="en\x01")}}, "Rejected"),
        ({"message": {**_message(language=5)}}, "Rejected"),
        ({"message": {**_message(content="")}}, "Rejected"),
        ({"message": {**_message(content="   ")}}, "Rejected"),
        ({"message": {**_message(content="A" * 513)}}, "Rejected"),
        ({"message": {**_message(content="bad\x07text")}}, "Rejected"),
        ({"message": {**_message(content=None)}}, "Rejected"),
        ({"message": {**_message(fmt="URI", content="ftp://example.com/x")}}, "Rejected"),
        ({"message": {**_message(startDateTime="not-a-date")}}, "Rejected"),
        ({"message": {**_message(endDateTime="not-a-date")}}, "Rejected"),
        ({"message": {**_message(endDateTime=_iso(BASE_TS - 1.0))}}, "Rejected"),
        ({"message": {**_message(startDateTime=_iso(BASE_TS + 10.0), endDateTime=_iso(BASE_TS + 10.0))}}, "Rejected"),
        ({"message": {**_message(transactionId=0)}}, "Rejected"),
        ({"message": {**_message(transactionId=True)}}, "Rejected"),
        ({"message": {**_message(transactionId="5")}}, "Rejected"),
    ]
    for payload, expected in bad_cases:
        status, rec, reason = store.set_message("evse-1", payload, now_ts=BASE_TS)
        assert status == expected and rec is None and reason, payload
    assert store.summary("evse-1", now_ts=BASE_TS + 30.0)["count"] == 1

    uri_ok = store.set_message(
        "evse-3",
        {"message": _message(3, "InFront", "Faulted", "URI", "https://example.com/notice", "en")},
        now_ts=BASE_TS,
    )
    assert uri_ok[0] == "Accepted"
    long_uri = store.set_message(
        "evse-3",
        {"message": _message(4, "InFront", "Faulted", "URI", "https://example.com/" + "a" * 1005)},
        now_ts=BASE_TS,
    )
    assert long_uri[0] == "Rejected"
    max_uri = store.set_message(
        "evse-3",
        {"message": _message(4, "InFront", "Faulted", "URI", "https://example.com/" + "a" * (1024 - 20))},
        now_ts=BASE_TS,
    )
    assert max_uri[0] == "Accepted"

    monkeypatch.setattr(display_module, "MAX_MESSAGES_PER_EVSE", 2)
    cap_store = DisplayMessageStore()
    assert cap_store.set_message("evse-1", {"message": _message(1)}, now_ts=BASE_TS)[0] == "Accepted"
    assert cap_store.set_message("evse-1", {"message": _message(2)}, now_ts=BASE_TS)[0] == "Accepted"
    over = cap_store.set_message("evse-1", {"message": _message(3)}, now_ts=BASE_TS)
    assert over[0] == "Rejected" and "capacity (2) reached" in over[2]
    replace_at_cap = cap_store.set_message("evse-1", {"message": _message(1, "AlwaysFront")}, now_ts=BASE_TS + 5.0)
    assert replace_at_cap[0] == "Replaced"
    expiring = cap_store.set_message(
        "evse-1", {"message": _message(1, "AlwaysFront", endDateTime=_iso(BASE_TS + 60.0))}, now_ts=BASE_TS + 5.0
    )
    assert expiring[0] == "Replaced"
    assert cap_store.set_message("evse-1", {"message": _message(3)}, now_ts=BASE_TS + 59.0)[0] == "Rejected"
    freed = cap_store.set_message("evse-1", {"message": _message(3)}, now_ts=BASE_TS + 60.0)
    assert freed[0] == "Accepted"
    assert sorted(cap_store.summary("evse-1", now_ts=BASE_TS + 60.0)["messages"], key=lambda m: m["id"])[0]["id"] == 2


def test_get_clear_filters_summary_and_expiry() -> None:
    store = DisplayMessageStore()
    entries = [
        _message(1, "AlwaysFront", "Charging", "UTF8", "Hello", "en"),
        _message(2, "NormalCycle", "Idle", "ASCII", "Idle mode", "en"),
        _message(3, "InFront", "Faulted", "URI", "https://example.com/x", "en", transactionId=7),
        _message(4, "NormalCycle", "Charging", "UTF8", "Scheduled", "tr", startDateTime=_iso(BASE_TS + 100.0)),
    ]
    for entry in entries:
        status, _record, reason = store.set_message("evse-1", {"message": entry}, now_ts=BASE_TS)
        assert status == "Accepted" and reason == "", entry

    summary = store.summary("evse-1", now_ts=BASE_TS)
    assert summary["count"] == 4 and summary["active"] == 3
    assert [item["id"] for item in summary["messages"]] == [1, 2, 3, 4]
    assert summary["messages"][3]["active"] is False
    assert store.summary("evse-1", now_ts=BASE_TS + 100.0)["active"] == 4
    assert store.summary("evse-2", now_ts=BASE_TS) == {"count": 0, "active": 0, "messages": []}

    ok, err, data = store.list_messages("evse-1", {}, now_ts=BASE_TS)
    assert ok and err == "" and data["status"] == "Accepted" and data["requestId"] is None
    assert [item["id"] for item in data["messageInfo"]] == [1, 2, 3, 4]
    ok, _, filtered = store.list_messages("evse-1", {"requestId": 42, "id": [1, 3]}, now_ts=BASE_TS)
    assert ok and filtered["requestId"] == 42 and [item["id"] for item in filtered["messageInfo"]] == [1, 3]
    ok, _, by_priority = store.list_messages("evse-1", {"priority": "NormalCycle"}, now_ts=BASE_TS)
    assert ok and [item["id"] for item in by_priority["messageInfo"]] == [2, 4]
    ok, _, by_state = store.list_messages("evse-1", {"state": "Faulted"}, now_ts=BASE_TS)
    assert ok and [item["id"] for item in by_state["messageInfo"]] == [3]
    assert by_state["messageInfo"][0]["transactionId"] == 7
    ok, _, combined = store.list_messages("evse-1", {"priority": "InFront", "state": "Faulted"}, now_ts=BASE_TS)
    assert ok and [item["id"] for item in combined["messageInfo"]] == [3]
    ok, _, empty = store.list_messages("evse-1", {"state": "Unavailable"}, now_ts=BASE_TS)
    assert ok and empty["status"] == "Unknown" and empty["messageInfo"] == []

    bad_filters: list[Any] = [
        "not-an-object",
        {"id": []},
        {"id": "1"},
        {"id": list(range(1, 34))},
        {"id": [0]},
        {"id": [True]},
        {"priority": "Urgent"},
        {"state": "Bogus"},
        {"requestId": -1},
        {"requestId": True},
        {"requestId": "1"},
    ]
    for bad in bad_filters:
        ok_bad, error, payload = store.list_messages("evse-1", bad, now_ts=BASE_TS)
        assert not ok_bad and error and payload == {}, bad

    for bad_clear in ("not-an-object", {}, {"id": 0}, {"id": True}, {"id": "1"}):
        status, rec, reason = store.clear_message("evse-1", bad_clear, now_ts=BASE_TS)
        assert status == "Rejected" and rec is None and reason, bad_clear
    missing = store.clear_message("evse-1", {"id": 99}, now_ts=BASE_TS)
    assert missing[0] == "Unknown" and missing[1] is None
    cleared = store.clear_message("evse-1", {"id": 1}, now_ts=BASE_TS)
    assert cleared[0] == "Accepted" and cleared[1] is not None and cleared[1]["id"] == 1
    assert store.clear_message("evse-1", {"id": 1}, now_ts=BASE_TS)[0] == "Unknown"
    assert store.summary("evse-1", now_ts=BASE_TS)["count"] == 3

    expiring = store.set_message(
        "evse-1",
        {"message": _message(5, "NormalCycle", "Idle", endDateTime=_iso(BASE_TS + 3600.0))},
        now_ts=BASE_TS,
    )
    assert expiring[0] == "Accepted"
    assert store.summary("evse-1", now_ts=BASE_TS + 3599.0)["count"] == 4
    final = store.summary("evse-1", now_ts=BASE_TS + 3600.0)
    assert final["count"] == 3 and all(item["id"] != 5 for item in final["messages"])
    assert store.clear_message("evse-1", {"id": 5}, now_ts=BASE_TS + 3600.0)[0] == "Unknown"


def test_ws_display_actions_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    bad_priority = _ws(core, "evse-1", "dm-1", "SetDisplayMessage", {"message": _message(1, "Urgent")})
    assert bad_priority == [3, "dm-1", {"status": "NotSupportedPriority"}]
    assert any("OCPP 2.0.1 SetDisplayMessage rejected (NotSupportedPriority)." in a.message for a in core.alerts)

    created = _ws(core, "evse-1", "dm-2", "SetDisplayMessage", {"message": _message(5, "AlwaysFront", "Charging")})
    assert created == [3, "dm-2", {"status": "Accepted"}]
    assert any("OCPP 2.0.1 display message 5 accepted (AlwaysFront)." in a.message for a in core.alerts)
    log_entry = next(entry for entry in core.ocpp_log if entry["action"] == "SetDisplayMessage" and entry["payload"]["id"] == 5)
    assert log_entry["payload"] == {"status": "Accepted", "id": 5, "priority": "AlwaysFront", "state": "Charging", "format": "UTF8"}

    replaced = _ws(core, "evse-1", "dm-3", "SetDisplayMessage", {"message": _message(5, "InFront", "Idle", content="Updated")})
    assert replaced == [3, "dm-3", {"status": "Replaced"}]
    assert any("OCPP 2.0.1 display message 5 replaced (InFront)." in a.message for a in core.alerts)

    bad_message = _ws(core, "evse-1", "dm-4", "SetDisplayMessage", {})
    assert bad_message == [3, "dm-4", {"status": "Rejected"}]
    assert any("OCPP 2.0.1 SetDisplayMessage rejected (Rejected)." in a.message for a in core.alerts)

    listed = _ws(core, "evse-1", "dm-5", "GetDisplayMessages", {"requestId": 3, "priority": "InFront"})
    assert listed[0] == 3 and listed[2]["requestId"] == 3 and listed[2]["status"] == "Accepted"
    assert [item["id"] for item in listed[2]["messageInfo"]] == [5]
    assert listed[2]["messageInfo"][0]["message"]["content"] == "Updated"
    empty = _ws(core, "evse-1", "dm-6", "GetDisplayMessages", {"state": "Faulted"})
    assert empty[0] == 3 and empty[2]["status"] == "Unknown" and empty[2]["messageInfo"] == []
    bad_query = _ws(core, "evse-1", "dm-7", "GetDisplayMessages", {"state": "Bogus"})
    assert bad_query[0] == 4 and bad_query[2] == "FormationViolation"
    assert any(entry["action"] == "GetDisplayMessages" and entry["payload"]["status"] == "Rejected" for entry in core.ocpp_log)

    cleared = _ws(core, "evse-1", "dm-8", "ClearDisplayMessage", {"id": 5})
    assert cleared == [3, "dm-8", {"status": "Accepted"}]
    assert any("OCPP 2.0.1 display message 5 cleared." in a.message for a in core.alerts)
    cleared_again = _ws(core, "evse-1", "dm-9", "ClearDisplayMessage", {"id": 5})
    assert cleared_again == [3, "dm-9", {"status": "Unknown"}]
    assert any("OCPP 2.0.1 ClearDisplayMessage rejected (Unknown)." in a.message for a in core.alerts)
    bad_clear = _ws(core, "evse-1", "dm-10", "ClearDisplayMessage", {})
    assert bad_clear == [3, "dm-10", {"status": "Rejected"}]
    assert any("OCPP 2.0.1 ClearDisplayMessage rejected (Rejected)." in a.message for a in core.alerts)

    _ws(core, "evse-1", "dm-11", "SetDisplayMessage", {"message": _message(6, "NormalCycle", "Idle", content="Stay charged")})
    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["display_messages"]
    assert summary["count"] == 1 and summary["active"] == 1
    assert summary["messages"][0]["id"] == 6 and summary["messages"][0]["message"]["content"] == "Stay charged"
    assert model["protocol"] == "ocpp2.0.1"


def test_display_message_window_and_lazy_expiry() -> None:
    store = DisplayMessageStore()
    scheduled = store.set_message(
        "evse-1",
        {"message": _message(1, "NormalCycle", "Idle", startDateTime=_iso(BASE_TS + 120.0), endDateTime=_iso(BASE_TS + 240.0))},
        now_ts=BASE_TS,
    )
    assert scheduled[0] == "Accepted" and scheduled[1] is not None and scheduled[1]["active"] is False
    assert scheduled[1]["startDateTime"] == _iso(BASE_TS + 120.0)
    assert scheduled[1]["endDateTime"] == _iso(BASE_TS + 240.0)
    assert store.summary("evse-1", now_ts=BASE_TS + 119.0)["active"] == 0
    assert store.summary("evse-1", now_ts=BASE_TS + 120.0)["active"] == 1
    assert store.summary("evse-1", now_ts=BASE_TS + 239.0)["active"] == 1
    assert store.summary("evse-1", now_ts=BASE_TS + 240.0)["count"] == 0

    tx_message = store.set_message(
        "evse-1",
        {"message": _message(2, "AlwaysFront", "Charging", transactionId=9)},
        now_ts=BASE_TS,
    )
    assert tx_message[0] == "Accepted" and tx_message[1] is not None
    assert tx_message[1]["transactionId"] == 9 and tx_message[1]["active"] is True
    ok, _, listed = store.list_messages("evse-1", {"id": [2]}, now_ts=BASE_TS)
    assert ok and listed["messageInfo"][0]["transactionId"] == 9

    # Expired entries are purged lazily when the next operation touches the EVSE.
    expired = store.set_message(
        "evse-1",
        {"message": _message(3, "NormalCycle", "Idle", endDateTime=_iso(BASE_TS + 10.0))},
        now_ts=BASE_TS,
    )
    assert expired[0] == "Accepted"
    assert store.list_messages("evse-1", {}, now_ts=BASE_TS + 11.0)[2]["messageInfo"][0]["id"] == 2
    assert store.clear_message("evse-1", {"id": 3}, now_ts=BASE_TS + 11.0)[0] == "Unknown"


def test_display_store_isolation_and_handler_fallback() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_display_store(core_a)
    assert store_a is get_display_store(core_a) and store_a is not get_display_store(core_b)

    store_a.set_message("evse-1", {"message": _message(1, "NormalCycle", "Idle", content="Only A")}, now_ts=BASE_TS)
    assert store_a.summary("evse-1", now_ts=BASE_TS)["count"] == 1
    assert store_a.summary("evse-2", now_ts=BASE_TS)["count"] == 0
    assert get_display_store(core_b).summary("evse-1", now_ts=BASE_TS)["count"] == 0
    assert get_display_store(core_b).clear_message("evse-1", {"id": 1}, now_ts=BASE_TS)[0] == "Unknown"

    fallback = json.loads(handle_display_action("evse-1", "dm-x", "NoSuchDisplayAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"

    reply = _ws(core_a, "evse-1", "dm-iso-1", "GetDisplayMessages", {"id": [1]})
    assert [item["id"] for item in reply[2]["messageInfo"]] == [1]
    other = _ws(core_b, "evse-1", "dm-iso-2", "GetDisplayMessages", {"id": [1]})
    assert other[2]["status"] == "Unknown" and other[2]["messageInfo"] == []
