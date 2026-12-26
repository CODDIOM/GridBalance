"""Tests for OCPP 2.0.1 NotifyEvent validation, bounded history and WS integration."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_events as events_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_events import (
    MAX_EVENT_AGE_S,
    MAX_EVENT_DATA,
    MAX_TECH_INFO_LEN,
    EventStore,
    get_event_store,
    handle_event_action,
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


def _event(timestamp: float | None = None, **overrides: Any) -> dict[str, Any]:
    event: dict[str, Any] = {
        "eventId": 7,
        "timestamp": _iso(BASE_TS if timestamp is None else timestamp),
        "trigger": "Alerting",
        "cause": 3,
        "actualValue": "42.5",
        "eventNotificationType": "PreconfiguredMonitor",
        "component": {"name": "EVSE", "instance": "main", "evse": {"id": 1, "connectorId": 2}},
        "variable": {"name": "SoCPct", "instance": "sensor"},
    }
    event.update(overrides)
    return event


def _payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "generatedAt": _iso(BASE_TS),
        "seqNo": 0,
        "tbc": False,
        "eventData": [_event()],
    }
    payload.update(overrides)
    return payload


def test_notify_event_validation_rules() -> None:
    store = EventStore()
    base_event = _event()
    bad_payloads: list[tuple[Any, float, str]] = [
        ("not-an-object", BASE_TS, "payload must be an object"),
        ({}, BASE_TS, "generatedAt must be an ISO-8601 timestamp"),
        (_payload(generatedAt="bad"), BASE_TS, "generatedAt must be an ISO-8601 timestamp"),
        (_payload(generatedAt=12), BASE_TS, "generatedAt must be an ISO-8601 timestamp"),
        (_payload(generatedAt=_iso(BASE_TS + 1.0)), BASE_TS, "generatedAt must not be in the future"),
        (
            _payload(generatedAt=_iso(BASE_TS - MAX_EVENT_AGE_S - 1.0)),
            BASE_TS,
            "generatedAt is older than 30 days",
        ),
        (_payload(seqNo=-1), BASE_TS, "seqNo must be a non-negative integer"),
        (_payload(seqNo=True), BASE_TS, "seqNo must be a non-negative integer"),
        (_payload(seqNo="1"), BASE_TS, "seqNo must be a non-negative integer"),
        (_payload(seqNo=2_147_483_648), BASE_TS, "seqNo must be a non-negative integer"),
        (_payload(tbc="yes"), BASE_TS, "tbc must be a boolean"),
        (_payload(eventData={}), BASE_TS, f"eventData must be a non-empty list of at most {MAX_EVENT_DATA} entries"),
        (_payload(eventData=[]), BASE_TS, f"eventData must be a non-empty list of at most {MAX_EVENT_DATA} entries"),
        (
            _payload(eventData=[base_event] * (MAX_EVENT_DATA + 1)),
            BASE_TS,
            f"eventData must be a non-empty list of at most {MAX_EVENT_DATA} entries",
        ),
        (_payload(eventData=["bad"]), BASE_TS, "eventData entries must be objects"),
        (_payload(eventData=[{**base_event, "eventId": "7"}]), BASE_TS, "eventId must be a non-negative integer"),
        (_payload(eventData=[{**base_event, "eventId": True}]), BASE_TS, "eventId must be a non-negative integer"),
        (_payload(eventData=[{**base_event, "timestamp": "bad"}]), BASE_TS, "timestamp must be an ISO-8601 timestamp"),
        (
            _payload(eventData=[{**base_event, "timestamp": _iso(BASE_TS + 1.0)}], generatedAt=_iso(BASE_TS - 1.0)),
            BASE_TS,
            "timestamp must not be in the future",
        ),
        (
            _payload(eventData=[{**base_event, "timestamp": _iso(BASE_TS + 5.0)}], generatedAt=_iso(BASE_TS)),
            BASE_TS + 10.0,
            "timestamp must not be after generatedAt",
        ),
        (
            _payload(eventData=[{**base_event, "timestamp": _iso(BASE_TS - MAX_EVENT_AGE_S - 1.0)}]),
            BASE_TS,
            "timestamp is older than 30 days",
        ),
        (_payload(eventData=[{**base_event, "trigger": "Instant"}]), BASE_TS, "trigger is invalid"),
        (_payload(eventData=[{**base_event, "cause": -1}]), BASE_TS, "cause must be a non-negative integer"),
        (_payload(eventData=[{**base_event, "cause": "3"}]), BASE_TS, "cause must be a non-negative integer"),
        (
            _payload(eventData=[{**base_event, "actualValue": ""}]),
            BASE_TS,
            "actualValue must be 1-128 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "actualValue": "x" * 129}]),
            BASE_TS,
            "actualValue must be 1-128 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "actualValue": "bad\x01"}],),
            BASE_TS,
            "actualValue must be 1-128 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "eventNotificationType": "Manual"}]),
            BASE_TS,
            "eventNotificationType is invalid",
        ),
        (
            _payload(eventData=[{**base_event, "techCode": ""}]),
            BASE_TS,
            "techCode must be 1-32 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "techCode": "T" * 33}]),
            BASE_TS,
            "techCode must be 1-32 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "techInfo": "x" * (MAX_TECH_INFO_LEN + 1)}]),
            BASE_TS,
            f"techInfo must be 1-{MAX_TECH_INFO_LEN} safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "techInfo": "bad\x7f"}]),
            BASE_TS,
            f"techInfo must be 1-{MAX_TECH_INFO_LEN} safe characters",
        ),
        (_payload(eventData=[{**base_event, "cleared": "no"}]), BASE_TS, "cleared must be a boolean"),
        (
            _payload(eventData=[{**base_event, "transactionId": True}]),
            BASE_TS,
            "transactionId must be a non-negative integer",
        ),
        (
            _payload(eventData=[{**base_event, "variableMonitoringId": -2}]),
            BASE_TS,
            "variableMonitoringId must be a non-negative integer",
        ),
        (
            _payload(eventData=[{**base_event, "component": "EVSE"}]),
            BASE_TS,
            "component must be an object",
        ),
        (
            _payload(eventData=[{**base_event, "component": {}}]),
            BASE_TS,
            "component.name must be 1-64 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "component": {"name": "EVSE", "instance": ""}}]),
            BASE_TS,
            "component.instance must be 1-64 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "component": {"name": "EVSE", "evse": "1"}}]),
            BASE_TS,
            "component.evse must be an object",
        ),
        (
            _payload(eventData=[{**base_event, "component": {"name": "EVSE", "evse": {}}}]),
            BASE_TS,
            "component.evse.id must be a non-negative integer",
        ),
        (
            _payload(eventData=[{**base_event, "component": {"name": "EVSE", "evse": {"id": 1, "connectorId": -1}}}]),
            BASE_TS,
            "component.evse.connectorId must be a non-negative integer",
        ),
        (
            _payload(eventData=[{**base_event, "component": {"name": "Bad\x01"}}]),
            BASE_TS,
            "component.name must be 1-64 safe characters",
        ),
        (_payload(eventData=[{**base_event, "variable": "SoCPct"}]), BASE_TS, "variable must be an object"),
        (
            _payload(eventData=[{**base_event, "variable": {"name": ""}}]),
            BASE_TS,
            "variable.name must be 1-64 safe characters",
        ),
        (
            _payload(eventData=[{**base_event, "variable": {"name": "SoCPct", "instance": "x" * 65}}]),
            BASE_TS,
            "variable.instance must be 1-64 safe characters",
        ),
    ]
    for payload, now_ts, expected_reason in bad_payloads:
        status, notification, reason = store.record("evse-1", payload, now_ts=now_ts)
        assert status == "Rejected" and notification is None, payload
        assert expected_reason in reason, (payload, reason)
    assert store.summary("evse-1") == {"count": 0, "cleared": 0, "last": None, "events": []}


def test_notify_event_normalization_and_multi_event_record() -> None:
    store = EventStore()
    payload = _payload(
        generatedAt="2027-01-15T10:00:00+02:00",
        seqNo=4,
        tbc=True,
        eventData=[
            _event(
                timestamp=BASE_TS - 60.0,
                techCode="  T01  ",
                techInfo="  threshold exceeded  ",
                transactionId=12,
                variableMonitoringId=3,
            )
        ],
    )
    status, notification, reason = store.record("evse-1", payload, now_ts=BASE_TS + 5.0)
    assert status == "Accepted" and reason == "" and notification is not None
    assert notification == {
        "seqNo": 4,
        "generatedAt": _iso(BASE_TS),
        "tbc": True,
        "count": 1,
        "alerting": 1,
        "sequenceStart": 1,
        "sequenceEnd": 1,
    }
    summary = store.summary("evse-1")
    assert summary["count"] == 1 and summary["cleared"] == 0 and summary["last"] is not None
    event = summary["events"][0]
    assert event["sequence"] == 1 and event["eventId"] == 7 and event["seqNo"] == 4
    assert event["timestamp"] == _iso(BASE_TS - 60.0)
    assert event["generatedAt"] == _iso(BASE_TS)
    assert event["receivedAt"] == _iso(BASE_TS + 5.0)
    assert event["techCode"] == "T01" and event["techInfo"] == "threshold exceeded"
    assert event["transactionId"] == 12 and event["variableMonitoringId"] == 3
    assert event["component"] == "EVSE" and event["componentInstance"] == "main"
    assert event["variable"] == "SoCPct" and event["variableInstance"] == "sensor"
    assert event["evseId"] == 1 and event["connectorId"] == 2
    assert event["cleared"] is False and event["tbc"] is True

    multi = _payload(
        generatedAt=_iso(BASE_TS + 2.0),
        seqNo=5,
        eventData=[
            _event(timestamp=BASE_TS + 1.0, trigger="Periodic", cleared=True, eventId=8),
            _event(timestamp=BASE_TS + 1.0, trigger="Delta", component={"name": "EVSE"}, eventId=9),
        ],
    )
    multi.pop("tbc")
    second = store.record("evse-1", multi, now_ts=BASE_TS + 5.0)
    assert second[0] == "Accepted" and second[1] is not None and second[2] == ""
    assert second[1]["tbc"] is False and second[1]["count"] == 2
    assert second[1]["alerting"] == 0
    assert second[1]["sequenceStart"] == 2 and second[1]["sequenceEnd"] == 3

    summary = store.summary("evse-1")
    assert summary["count"] == 3 and summary["cleared"] == 1
    assert [event["sequence"] for event in summary["events"]] == [3, 2, 1]
    assert summary["last"] is not None and summary["last"]["sequence"] == 3
    assert summary["last"]["eventId"] == 9 and summary["last"]["componentInstance"] is None
    assert summary["last"]["evseId"] is None and summary["last"]["connectorId"] is None
    second_event = summary["events"][1]
    assert second_event["eventId"] == 8 and second_event["trigger"] == "Periodic" and second_event["cleared"] is True
    assert store.summary("evse-2") == {"count": 0, "cleared": 0, "last": None, "events": []}


def test_notify_event_history_bound_and_seq_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(events_module, "MAX_EVENTS_PER_EVSE", 3)
    store = EventStore()
    first = store.record("evse-1", _payload(seqNo=1), now_ts=BASE_TS)
    assert first[0] == "Accepted" and first[1] is not None and first[1]["sequenceEnd"] == 1
    second = store.record(
        "evse-1",
        _payload(
            seqNo=2,
            eventData=[_event(eventId=10), _event(eventId=11, cleared=True)],
        ),
        now_ts=BASE_TS + 1.0,
    )
    assert second[0] == "Accepted" and second[1] is not None
    assert second[1]["sequenceStart"] == 2 and second[1]["sequenceEnd"] == 3
    summary = store.summary("evse-1")
    assert summary["count"] == 3 and [event["sequence"] for event in summary["events"]] == [3, 2, 1]
    assert summary["last"] is not None and summary["last"]["sequence"] == 3

    third = store.record("evse-1", _payload(seqNo=3), now_ts=BASE_TS + 2.0)
    assert third[0] == "Accepted" and third[1] is not None and third[1]["sequenceEnd"] == 4
    bounded = store.summary("evse-1")
    assert bounded["count"] == 3
    assert [event["sequence"] for event in bounded["events"]] == [4, 3, 2]
    assert bounded["cleared"] == 1 and bounded["last"]["eventId"] == 7

    rejected = store.record("evse-1", _payload(seqNo=-5), now_ts=BASE_TS + 3.0)
    assert rejected[0] == "Rejected" and rejected[1] is None
    assert store.summary("evse-1")["count"] == 3

    other = store.record("evse-2", _payload(seqNo=99), now_ts=BASE_TS + 4.0)
    assert other[0] == "Accepted" and other[1] is not None and other[1]["sequenceEnd"] == 1
    assert [event["sequence"] for event in store.summary("evse-2")["events"]] == [1]
    assert [event["sequence"] for event in store.summary("evse-1")["events"]] == [4, 3, 2]


def test_ws_notify_event_actions_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    now_ts = time.time()
    stamp = _iso(now_ts)
    alerting = _ws(
        core,
        "evse-1",
        "ne-1",
        "NotifyEvent",
        _payload(generatedAt=stamp, seqNo=7, eventData=[_event(timestamp=now_ts)]),
    )
    assert alerting == [3, "ne-1", {}]
    warning_alert = core.alerts[0]
    assert warning_alert.severity == "warning"
    assert warning_alert.message == "OCPP 2.0.1 NotifyEvent recorded (1 events, seqNo 7)."
    accepted_log = next(entry for entry in core.ocpp_log if entry["action"] == "NotifyEvent")
    assert accepted_log["payload"] == {
        "status": "Accepted",
        "seqNo": 7,
        "generatedAt": stamp,
        "count": 1,
        "alerting": 1,
    }

    info = _ws(
        core,
        "evse-1",
        "ne-2",
        "NotifyEvent",
        _payload(
            generatedAt=stamp,
            seqNo=8,
            eventData=[_event(timestamp=now_ts, eventId=20, trigger="Periodic", cleared=True)],
        ),
    )
    assert info == [3, "ne-2", {}]
    info_alert = core.alerts[0]
    assert info_alert.severity == "info"
    assert info_alert.message == "OCPP 2.0.1 NotifyEvent recorded (1 events, seqNo 8)."

    rejected = _ws(core, "evse-1", "ne-3", "NotifyEvent", {})
    assert rejected == [4, "ne-3", "FormationViolation", "generatedAt must be an ISO-8601 timestamp", {}]
    rejected_alert = core.alerts[0]
    assert rejected_alert.severity == "warning"
    assert rejected_alert.message == (
        "OCPP 2.0.1 NotifyEvent rejected (generatedAt must be an ISO-8601 timestamp)."
    )
    rejected_logs = [
        entry
        for entry in core.ocpp_log
        if entry["action"] == "NotifyEvent" and entry["payload"].get("status") == "Rejected"
    ]
    assert len(rejected_logs) == 1
    assert rejected_logs[0]["payload"]["reason"] == "generatedAt must be an ISO-8601 timestamp"

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["events"]
    assert summary["count"] == 2 and summary["cleared"] == 1
    assert [event["sequence"] for event in summary["events"]] == [2, 1]
    assert summary["last"]["eventId"] == 20 and summary["last"]["trigger"] == "Periodic"
    assert summary["events"][1]["eventId"] == 7 and summary["events"][1]["trigger"] == "Alerting"
    assert summary["events"][1]["seqNo"] == 7 and summary["events"][1]["techInfo"] is None


def test_event_store_age_boundaries_isolation_and_handler_fallback() -> None:
    store = EventStore()
    boundary = store.record(
        "evse-1",
        _payload(
            generatedAt=_iso(BASE_TS - MAX_EVENT_AGE_S),
            eventData=[_event(timestamp=BASE_TS - MAX_EVENT_AGE_S)],
        ),
        now_ts=BASE_TS,
    )
    assert boundary[0] == "Accepted" and boundary[1] is not None
    assert boundary[1]["count"] == 1
    assert store.summary("evse-1")["events"][0]["timestamp"] == _iso(BASE_TS - MAX_EVENT_AGE_S)

    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_event_store(core_a)
    assert store_a is get_event_store(core_a) and store_a is not get_event_store(core_b)

    now_ts = time.time()
    stamp = _iso(now_ts)
    first = _ws(
        core_a,
        "evse-1",
        "ne-iso-1",
        "NotifyEvent",
        _payload(generatedAt=stamp, seqNo=1, eventData=[_event(timestamp=now_ts)]),
    )
    assert first == [3, "ne-iso-1", {}]
    second = _ws(
        core_a,
        "evse-1",
        "ne-iso-2",
        "NotifyEvent",
        _payload(
            generatedAt=stamp,
            seqNo=2,
            eventData=[_event(timestamp=now_ts, eventId=30, trigger="Delta")],
        ),
    )
    assert second == [3, "ne-iso-2", {}]
    other_evse = _ws(
        core_a,
        "evse-2",
        "ne-iso-3",
        "NotifyEvent",
        _payload(generatedAt=stamp, seqNo=1, eventData=[_event(timestamp=now_ts)]),
    )
    assert other_evse == [3, "ne-iso-3", {}]
    assert [event["sequence"] for event in store_a.summary("evse-1")["events"]] == [2, 1]
    assert [event["sequence"] for event in store_a.summary("evse-2")["events"]] == [1]
    assert get_event_store(core_b).summary("evse-1") == {
        "count": 0,
        "cleared": 0,
        "last": None,
        "events": [],
    }

    fallback = json.loads(handle_event_action("evse-1", "ne-x", "NoSuchEventAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"
    invalid_b = _ws(
        core_b,
        "evse-1",
        "ne-iso-4",
        "NotifyEvent",
        _payload(generatedAt=stamp, seqNo=-1, eventData=[_event(timestamp=now_ts)]),
    )
    assert invalid_b[0] == 4 and invalid_b[2] == "FormationViolation"
    assert store_a.summary("evse-1")["count"] == 2
