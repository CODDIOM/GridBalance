"""Tests for OCPP 2.0.1 SecurityEventNotification validation, history and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_security_events as security_events_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_security_events import (
    DEFAULT_TECH_INFO,
    MAX_EVENT_AGE_S,
    MAX_TECH_INFO_LEN,
    MAX_TYPE_LEN,
    SecurityEventStore,
    get_security_event_store,
    handle_security_event_action,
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


def test_security_event_validation_and_classification() -> None:
    store = SecurityEventStore()
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, f"type must be 1-{MAX_TYPE_LEN} safe characters"),
        ({"type": ""}, f"type must be 1-{MAX_TYPE_LEN} safe characters"),
        ({"type": "   "}, f"type must be 1-{MAX_TYPE_LEN} safe characters"),
        ({"type": 5}, f"type must be 1-{MAX_TYPE_LEN} safe characters"),
        ({"type": "A" * (MAX_TYPE_LEN + 1)}, f"type must be 1-{MAX_TYPE_LEN} safe characters"),
        ({"type": "Bad\x01Type"}, f"type must be 1-{MAX_TYPE_LEN} safe characters"),
        ({"type": "Bad\x7fType"}, f"type must be 1-{MAX_TYPE_LEN} safe characters"),
        ({"type": "TamperDetectionActivated", "timestamp": "not-a-date"}, "timestamp must be an ISO-8601 timestamp"),
        ({"type": "TamperDetectionActivated", "timestamp": 123}, "timestamp must be an ISO-8601 timestamp"),
        (
            {"type": "TamperDetectionActivated", "timestamp": _iso(BASE_TS + 1.0)},
            "timestamp must not be in the future",
        ),
        (
            {
                "type": "TamperDetectionActivated",
                "timestamp": _iso(BASE_TS - MAX_EVENT_AGE_S - 1.0),
            },
            "timestamp is older than 30 days",
        ),
        ({"type": "TamperDetectionActivated", "techInfo": 7}, "techInfo must be a string"),
        (
            {"type": "TamperDetectionActivated", "techInfo": "A" * (MAX_TECH_INFO_LEN + 1)},
            f"techInfo must be at most {MAX_TECH_INFO_LEN} safe characters",
        ),
        (
            {"type": "TamperDetectionActivated", "techInfo": "bad\x01info"},
            f"techInfo must be at most {MAX_TECH_INFO_LEN} safe characters",
        ),
    ]
    for payload, expected_reason in bad_payloads:
        status, record, reason = store.record("evse-1", payload, now_ts=BASE_TS)
        assert status == "Rejected" and record is None and expected_reason in reason, payload
    assert store.summary("evse-1") == {"count": 0, "critical": 0, "last": None, "events": []}

    critical = store.record("evse-1", {"type": "TamperDetectionActivated"}, now_ts=BASE_TS)
    assert critical[0] == "Accepted" and critical[1] is not None and critical[2] == ""
    record = critical[1]
    assert record == {
        "sequence": 1,
        "type": "TamperDetectionActivated",
        "severity": "critical",
        "techInfo": DEFAULT_TECH_INFO,
        "timestamp": _iso(BASE_TS),
        "receivedAt": _iso(BASE_TS),
    }
    warning = store.record(
        "evse-1",
        {"type": "  StartupOfTheDevice  ", "techInfo": "  boot complete  "},
        now_ts=BASE_TS + 1.0,
    )
    assert warning[0] == "Accepted" and warning[1] is not None
    assert warning[1]["type"] == "StartupOfTheDevice" and warning[1]["severity"] == "warning"
    assert warning[1]["techInfo"] == "boot complete" and warning[1]["sequence"] == 2
    assert warning[1]["timestamp"] == _iso(BASE_TS + 1.0)

    maxed = store.record(
        "evse-1",
        {"type": "A" * MAX_TYPE_LEN, "techInfo": "B" * MAX_TECH_INFO_LEN},
        now_ts=BASE_TS + 2.0,
    )
    assert maxed[0] == "Accepted" and maxed[1] is not None
    assert len(maxed[1]["type"]) == MAX_TYPE_LEN and len(maxed[1]["techInfo"]) == MAX_TECH_INFO_LEN
    assert maxed[1]["severity"] == "warning"

    keywords = ("unauthorized", "malicious", "breach", "attack")
    for keyword in keywords:
        status, rec, _ = store.record("evse-classify", {"type": f"Event{keyword.title()}"}, now_ts=BASE_TS)
        assert status == "Accepted" and rec is not None and rec["severity"] == "critical", keyword


def test_security_event_history_bound_and_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security_events_module, "MAX_EVENTS_PER_EVSE", 2)
    store = SecurityEventStore()
    first = store.record("evse-1", {"type": "TamperDetectionActivated", "techInfo": "one"}, now_ts=BASE_TS)
    second = store.record("evse-1", {"type": "StartupOfTheDevice", "techInfo": "two"}, now_ts=BASE_TS + 1.0)
    third = store.record("evse-1", {"type": "InvalidFirmware", "techInfo": "three"}, now_ts=BASE_TS + 2.0)
    assert first[1] is not None and first[1]["sequence"] == 1
    assert second[1] is not None and second[1]["sequence"] == 2
    assert third[1] is not None and third[0] == "Accepted" and third[1]["sequence"] == 3

    summary = store.summary("evse-1")
    assert summary["count"] == 2 and summary["critical"] == 1
    assert [event["sequence"] for event in summary["events"]] == [3, 2]
    assert [event["techInfo"] for event in summary["events"]] == ["three", "two"]
    assert summary["last"] is not None and summary["last"]["sequence"] == 3
    assert summary["last"]["severity"] == "critical"
    assert store.summary("evse-2") == {"count": 0, "critical": 0, "last": None, "events": []}

    fourth = store.record("evse-1", {"type": "StartupOfTheDevice"}, now_ts=BASE_TS + 3.0)
    assert fourth[0] == "Accepted" and fourth[1] is not None and fourth[1]["sequence"] == 4
    bounded = store.summary("evse-1")
    assert [event["sequence"] for event in bounded["events"]] == [4, 3]
    assert bounded["count"] == 2
    assert bounded["critical"] == 1 and bounded["last"]["type"] == "StartupOfTheDevice"

    rejected = store.record("evse-1", {}, now_ts=BASE_TS + 4.0)
    assert rejected[0] == "Rejected" and rejected[1] is None
    assert store.summary("evse-1")["count"] == 2


def test_ws_security_event_actions_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    critical = _ws(
        core,
        "evse-1",
        "se-1",
        "SecurityEventNotification",
        {"type": "TamperDetectionActivated", "techInfo": "Enclosure opened"},
    )
    assert critical == [3, "se-1", {}]
    critical_alert = next(a for a in core.alerts if "TamperDetectionActivated" in a.message)
    assert critical_alert.severity == "critical" and critical_alert.message == (
        "OCPP 2.0.1 security event TamperDetectionActivated recorded (critical)."
    )
    accepted_log = next(entry for entry in core.ocpp_log if entry["action"] == "SecurityEventNotification")
    assert accepted_log["payload"]["status"] == "Accepted"
    assert accepted_log["payload"]["sequence"] == 1
    assert accepted_log["payload"]["techInfo"] == "Enclosure opened"
    assert accepted_log["payload"]["severity"] == "critical"

    warning = _ws(core, "evse-1", "se-2", "SecurityEventNotification", {"type": "StartupOfTheDevice"})
    assert warning == [3, "se-2", {}]
    warning_alert = core.alerts[0]
    assert warning_alert.severity == "warning"
    assert warning_alert.message == "OCPP 2.0.1 security event StartupOfTheDevice recorded (warning)."

    rejected = _ws(core, "evse-1", "se-3", "SecurityEventNotification", {})
    assert rejected == [4, "se-3", "FormationViolation", "type must be 1-64 safe characters", {}]
    rejected_alert = core.alerts[0]
    assert rejected_alert.severity == "warning"
    assert rejected_alert.message == (
        "OCPP 2.0.1 SecurityEventNotification rejected (type must be 1-64 safe characters)."
    )
    rejected_logs = [
        entry
        for entry in core.ocpp_log
        if entry["action"] == "SecurityEventNotification" and entry["payload"].get("status") == "Rejected"
    ]
    assert len(rejected_logs) == 1 and rejected_logs[0]["payload"]["reason"] == "type must be 1-64 safe characters"

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["security_events"]
    assert summary["count"] == 2 and summary["critical"] == 1
    assert [event["sequence"] for event in summary["events"]] == [2, 1]
    assert summary["last"]["type"] == "StartupOfTheDevice"
    assert summary["events"][1]["type"] == "TamperDetectionActivated"
    assert summary["events"][1]["techInfo"] == "Enclosure opened"


def test_security_event_timestamp_window_and_normalization() -> None:
    store = SecurityEventStore()
    exact_oldest = store.record(
        "evse-1",
        {"type": "TamperDetectionActivated", "timestamp": _iso(BASE_TS - MAX_EVENT_AGE_S)},
        now_ts=BASE_TS,
    )
    assert exact_oldest[0] == "Accepted" and exact_oldest[1] is not None
    assert exact_oldest[1]["timestamp"] == _iso(BASE_TS - MAX_EVENT_AGE_S)

    offset = store.record(
        "evse-1",
        {"type": "StartupOfTheDevice", "timestamp": "2027-01-15T10:00:00+02:00"},
        now_ts=BASE_TS + 1.0,
    )
    assert offset[0] == "Accepted" and offset[1] is not None
    assert offset[1]["timestamp"] == _iso(BASE_TS)
    assert offset[1]["receivedAt"] == _iso(BASE_TS + 1.0)

    naive = store.record(
        "evse-1",
        {"type": "StartupOfTheDevice", "timestamp": "2027-01-15T07:59:00"},
        now_ts=BASE_TS,
    )
    assert naive[0] == "Accepted" and naive[1] is not None
    assert naive[1]["timestamp"] == _iso(BASE_TS - 60.0)

    missing = store.record("evse-1", {"type": "StartupOfTheDevice"}, now_ts=BASE_TS + 5.0)
    assert missing[0] == "Accepted" and missing[1] is not None
    assert missing[1]["timestamp"] == _iso(BASE_TS + 5.0)
    assert missing[1]["receivedAt"] == _iso(BASE_TS + 5.0)

    future = store.record(
        "evse-1",
        {"type": "StartupOfTheDevice", "timestamp": _iso(BASE_TS + 1.0)},
        now_ts=BASE_TS,
    )
    assert future[0] == "Rejected" and future[1] is None
    assert "must not be in the future" in future[2]
    too_old = store.record(
        "evse-1",
        {"type": "StartupOfTheDevice", "timestamp": _iso(BASE_TS - MAX_EVENT_AGE_S - 0.1)},
        now_ts=BASE_TS,
    )
    assert too_old[0] == "Rejected" and too_old[1] is None
    assert "older than 30 days" in too_old[2]
    assert store.summary("evse-1")["count"] == 4


def test_security_event_store_isolation_and_handler_fallback() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_security_event_store(core_a)
    assert store_a is get_security_event_store(core_a) and store_a is not get_security_event_store(core_b)

    first = _ws(core_a, "evse-1", "se-iso-1", "SecurityEventNotification", {"type": "TamperDetectionActivated"})
    assert first == [3, "se-iso-1", {}]
    assert store_a.summary("evse-1")["count"] == 1
    assert store_a.summary("evse-2")["count"] == 0
    assert get_security_event_store(core_b).summary("evse-1")["count"] == 0

    second = _ws(core_a, "evse-2", "se-iso-2", "SecurityEventNotification", {"type": "StartupOfTheDevice"})
    assert second == [3, "se-iso-2", {}]
    assert store_a.summary("evse-2")["count"] == 1
    assert store_a.summary("evse-1")["count"] == 1
    assert get_security_event_store(core_b).summary("evse-1") == {
        "count": 0,
        "critical": 0,
        "last": None,
        "events": [],
    }

    fallback = json.loads(handle_security_event_action("evse-1", "se-x", "NoSuchSecurityAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"

    invalid_b = _ws(core_b, "evse-1", "se-iso-3", "SecurityEventNotification", {"type": "Bad\x02Type"})
    assert invalid_b[0] == 4 and invalid_b[2] == "FormationViolation"
    assert store_a.summary("evse-1")["count"] == 1
