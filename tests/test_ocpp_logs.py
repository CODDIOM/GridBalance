"""Tests for OCPP 2.0.1 log collection lifecycle, validation and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_logs as log_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_logs import LogStore, get_log_store, handle_log_action
from backend.ocpp_ws import process_ocpp_frame

BASE_TS = 1_800_000_000.0  # 2027-01-15T08:00:00Z
REMOTE = "https://logs.example.com/upload"


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _log_payload(
    request_id: Any = 1,
    log_type: Any = "DiagnosticsLog",
    remote: Any = REMOTE,
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {"requestId": request_id, "logType": log_type, "remoteLocation": remote}
    data.update(extra)
    return data


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_getlog_request_validation_and_bounds() -> None:
    store = LogStore()
    no_request = {k: v for k, v in _log_payload().items() if k != "requestId"}
    no_remote = {k: v for k, v in _log_payload().items() if k != "remoteLocation"}
    bad_requests: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, "unsupported logType"),
        (_log_payload(log_type="AuditLog"), "unsupported logType"),
        (no_request, "requestId must be a positive integer"),
        (_log_payload(request_id=0), "requestId must be a positive integer"),
        (_log_payload(request_id=-4), "requestId must be a positive integer"),
        (_log_payload(request_id=True), "requestId must be a positive integer"),
        (_log_payload(request_id="2"), "requestId must be a positive integer"),
        (_log_payload(request_id=2_147_483_648), "requestId must be a positive integer"),
        (no_remote, "remoteLocation must be an http(s) URL"),
        (_log_payload(remote=None), "remoteLocation must be an http(s) URL"),
        (_log_payload(remote="ftp://logs.example.com/upload"), "remoteLocation must be an http(s) URL"),
        (_log_payload(remote="https://user:pass@logs.example.com/upload"), "remoteLocation must be an http(s) URL"),
        (_log_payload(remote="https://logs.example.com/a b"), "remoteLocation must be an http(s) URL"),
        (_log_payload(remote="https://"), "remoteLocation must be an http(s) URL"),
        (_log_payload(remote="https://logs.example.com/\x01"), "remoteLocation must be an http(s) URL"),
        (_log_payload(remote="https://logs.example.com/" + "a" * 500), "remoteLocation must be an http(s) URL"),
        (_log_payload(retries=-1), "retries must be an integer between 0 and 10"),
        (_log_payload(retries=11), "retries must be an integer between 0 and 10"),
        (_log_payload(retries=True), "retries must be an integer between 0 and 10"),
        (_log_payload(retries="2"), "retries must be an integer between 0 and 10"),
        (_log_payload(retryInterval=0), "retryInterval must be an integer between 1 and 300"),
        (_log_payload(retryInterval=301), "retryInterval must be an integer between 1 and 300"),
        (_log_payload(retryInterval=False), "retryInterval must be an integer between 1 and 300"),
        (_log_payload(retryInterval="5"), "retryInterval must be an integer between 1 and 300"),
        (_log_payload(oldestTimestamp="bad"), "oldestTimestamp must be an ISO-8601 timestamp"),
        (_log_payload(latestTimestamp="bad"), "latestTimestamp must be an ISO-8601 timestamp"),
        (_log_payload(oldestTimestamp=_iso(BASE_TS + 1.0)), "oldestTimestamp must not be in the future"),
        (_log_payload(latestTimestamp=_iso(BASE_TS + 1.0)), "latestTimestamp must not be in the future"),
        (
            _log_payload(oldestTimestamp=_iso(BASE_TS - 1.0), latestTimestamp=_iso(BASE_TS - 10.0)),
            "oldestTimestamp must not be after latestTimestamp",
        ),
    ]
    for payload, expected_reason in bad_requests:
        status, job, reason = store.request_log("evse-1", payload, now_ts=BASE_TS)
        assert status == "Rejected" and job is None and expected_reason in reason, payload
    assert store.summary("evse-1")["count"] == 0

    minimal = store.request_log("evse-min", _log_payload(1), now_ts=BASE_TS)
    assert minimal[0] == "Accepted" and minimal[1] is not None and minimal[2] == ""
    assert minimal[1]["requestId"] == 1 and minimal[1]["logType"] == "DiagnosticsLog"
    assert minimal[1]["filename"] == "diagnosticslog-1.log"
    assert minimal[1]["retries"] is None and minimal[1]["retryInterval"] is None
    assert minimal[1]["oldestTimestamp"] is None and minimal[1]["latestTimestamp"] is None
    assert minimal[1]["status"] == "Accepted" and minimal[1]["active"] is True
    assert minimal[1]["canceledRequestId"] is None and minimal[1]["completedAt"] is None
    assert minimal[1]["createdAt"] == _iso(BASE_TS) and minimal[1]["updatedAt"] == _iso(BASE_TS)

    bounded = store.request_log(
        "evse-bounds",
        _log_payload(
            2,
            "SecurityLog",
            "  https://logs.example.com/upload?token=abc  ",
            retries=0,
            retryInterval=1,
            oldestTimestamp=_iso(BASE_TS - 100.0),
            latestTimestamp=_iso(BASE_TS),
        ),
        now_ts=BASE_TS,
    )
    assert bounded[0] == "Accepted" and bounded[1] is not None
    record = bounded[1]
    assert record["remoteLocation"] == "https://logs.example.com/upload?token=abc"
    assert record["filename"] == "securitylog-2.log"
    assert record["retries"] == 0 and record["retryInterval"] == 1
    assert record["oldestTimestamp"] == _iso(BASE_TS - 100.0)
    assert record["latestTimestamp"] == _iso(BASE_TS)
    assert record["logType"] == "SecurityLog" and record["active"] is True

    maxed = store.request_log(
        "evse-max", _log_payload(3, retries=10, retryInterval=300), now_ts=BASE_TS
    )
    assert maxed[0] == "Accepted" and maxed[1] is not None
    assert maxed[1]["retries"] == 10 and maxed[1]["retryInterval"] == 300
    assert maxed[1]["oldestTimestamp"] is None and maxed[1]["latestTimestamp"] is None

    offset = store.request_log(
        "evse-offset",
        _log_payload(4, oldestTimestamp="2027-01-15T07:00:00+02:00"),
        now_ts=BASE_TS + 10.0,
    )
    assert offset[0] == "Accepted" and offset[1] is not None
    assert offset[1]["oldestTimestamp"] == _iso(BASE_TS - 3 * 3600.0)


def test_getlog_cancellation_capacity_and_duplicate_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(log_module, "MAX_LOG_JOBS", 2)
    store = LogStore()
    first = store.request_log("evse-1", _log_payload(1), now_ts=BASE_TS)
    assert first[0] == "Accepted" and first[1] is not None and first[1]["active"] is True

    rejected = store.request_log("evse-1", _log_payload(2, remote="ftp://bad"), now_ts=BASE_TS + 5.0)
    assert rejected[0] == "Rejected"
    assert store.summary("evse-1")["active"]["requestId"] == 1
    assert store.summary("evse-1")["count"] == 1

    second = store.request_log("evse-1", _log_payload(2, "SecurityLog"), now_ts=BASE_TS + 10.0)
    assert second[0] == "AcceptedCanceled" and second[1] is not None
    assert second[1]["requestId"] == 2 and second[1]["canceledRequestId"] == 1
    assert second[1]["status"] == "Accepted" and second[1]["active"] is True
    summary = store.summary("evse-1")
    assert summary["active"]["requestId"] == 2 and summary["count"] == 2
    jobs = {job["requestId"]: job for job in summary["jobs"]}
    assert jobs[1]["status"] == "AcceptedCanceled" and jobs[1]["active"] is False
    assert jobs[1]["completedAt"] == _iso(BASE_TS + 10.0)
    assert jobs[2]["status"] == "Accepted" and jobs[2]["active"] is True

    duplicate_active = store.request_log("evse-1", _log_payload(2), now_ts=BASE_TS + 15.0)
    assert duplicate_active[0] == "Rejected" and "duplicate requestId 2" in duplicate_active[2]
    duplicate_completed = store.request_log("evse-1", _log_payload(1), now_ts=BASE_TS + 16.0)
    assert duplicate_completed[0] == "Rejected" and "duplicate requestId 1" in duplicate_completed[2]
    assert store.summary("evse-1")["active"]["requestId"] == 2

    third = store.request_log("evse-1", _log_payload(3), now_ts=BASE_TS + 20.0)
    assert third[0] == "AcceptedCanceled" and third[1] is not None
    summary = store.summary("evse-1")
    assert [job["requestId"] for job in summary["jobs"]] == [2, 3]
    assert summary["jobs"][0]["status"] == "AcceptedCanceled"
    assert summary["active"]["requestId"] == 3 and third[1]["canceledRequestId"] == 2

    other_evse = store.request_log("evse-2", _log_payload(1), now_ts=BASE_TS + 21.0)
    assert other_evse[0] == "Accepted"
    assert store.summary("evse-2")["active"]["requestId"] == 1

    ok, error, job = store.apply_status("evse-1", {"status": "Uploaded", "requestId": 3}, now_ts=BASE_TS + 25.0)
    assert ok and error == "" and job is not None and job["status"] == "Uploaded" and job["active"] is False
    fourth = store.request_log("evse-1", _log_payload(4), now_ts=BASE_TS + 30.0)
    assert fourth[0] == "Accepted" and fourth[1] is not None and fourth[1]["canceledRequestId"] is None
    summary = store.summary("evse-1")
    assert [job["requestId"] for job in summary["jobs"]] == [3, 4]
    assert summary["jobs"][0]["status"] == "Uploaded" and summary["active"]["requestId"] == 4


def test_log_status_notification_transitions() -> None:
    store = LogStore()
    assert store.request_log("evse-1", _log_payload(1), now_ts=BASE_TS)[0] == "Accepted"

    bad_updates: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, "unknown log status"),
        ({"status": "Done", "requestId": 1}, "unknown log status"),
        ({"status": "Uploading"}, "requestId is required for log status updates"),
        ({"status": "Uploading", "requestId": 0}, "requestId must be a positive integer"),
        ({"status": "Uploading", "requestId": True}, "requestId must be a positive integer"),
        ({"status": "Uploading", "requestId": "1"}, "requestId must be a positive integer"),
        ({"status": "Uploading", "requestId": 99}, "unknown log request id"),
        ({"status": "Idle"}, "log upload still in progress"),
        ({"status": "Idle", "requestId": 1}, "log upload still in progress"),
    ]
    for payload, expected in bad_updates:
        ok, error, job = store.apply_status("evse-1", payload, now_ts=BASE_TS + 1.0)
        assert not ok and expected in error and job is None, payload
    assert store.summary("evse-1")["active"]["status"] == "Accepted"

    ok, error, job = store.apply_status("evse-1", {"status": "Uploading", "requestId": 1}, now_ts=BASE_TS + 5.0)
    assert ok and error == "" and job is not None
    assert job["status"] == "Uploading" and job["active"] is True and job["completedAt"] is None
    assert job["updatedAt"] == _iso(BASE_TS + 5.0)
    duplicate = store.apply_status("evse-1", {"status": "Uploading", "requestId": 1}, now_ts=BASE_TS + 6.0)
    assert not duplicate[0] and "invalid log status transition Uploading -> Uploading" in duplicate[1]

    ok, error, done = store.apply_status("evse-1", {"status": "Uploaded", "requestId": 1}, now_ts=BASE_TS + 10.0)
    assert ok and error == "" and done is not None
    assert done["status"] == "Uploaded" and done["active"] is False
    assert done["completedAt"] == _iso(BASE_TS + 10.0)
    terminal = store.apply_status("evse-1", {"status": "UploadFailure", "requestId": 1}, now_ts=BASE_TS + 11.0)
    assert not terminal[0] and terminal[1] == "log request already completed"
    idle = store.apply_status("evse-1", {"status": "Idle"}, now_ts=BASE_TS + 12.0)
    assert idle == (True, "", None)
    assert store.apply_status("evse-1", {"status": "Idle", "requestId": 1}, now_ts=BASE_TS + 12.0) == (True, "", None)
    unknown_idle = store.apply_status("evse-1", {"status": "Idle", "requestId": 99}, now_ts=BASE_TS + 12.0)
    assert not unknown_idle[0] and unknown_idle[1] == "unknown log request id"

    assert store.request_log("evse-1", _log_payload(2), now_ts=BASE_TS + 20.0)[0] == "Accepted"
    failed = store.apply_status("evse-1", {"status": "UploadFailure", "requestId": 2}, now_ts=BASE_TS + 25.0)
    assert failed[0] and failed[2] is not None and failed[2]["status"] == "UploadFailure"

    assert store.request_log("evse-1", _log_payload(3), now_ts=BASE_TS + 30.0)[0] == "Accepted"
    canceled = store.apply_status("evse-1", {"status": "AcceptedCanceled", "requestId": 3}, now_ts=BASE_TS + 35.0)
    assert canceled[0] and canceled[2] is not None and canceled[2]["status"] == "AcceptedCanceled"

    assert store.request_log("evse-1", _log_payload(4), now_ts=BASE_TS + 40.0)[0] == "Accepted"
    replacement = store.request_log("evse-1", _log_payload(5), now_ts=BASE_TS + 50.0)
    assert replacement[0] == "AcceptedCanceled"
    summary = store.summary("evse-1")
    assert summary["active"]["requestId"] == 5
    job4 = next(job for job in summary["jobs"] if job["requestId"] == 4)
    assert job4["status"] == "AcceptedCanceled" and job4["canceledRequestId"] is None
    idempotent = store.apply_status(
        "evse-1", {"status": "AcceptedCanceled", "requestId": 4}, now_ts=BASE_TS + 55.0
    )
    assert idempotent[0] and idempotent[2] is not None and idempotent[2]["status"] == "AcceptedCanceled"
    completed = store.apply_status("evse-1", {"status": "Uploaded", "requestId": 4}, now_ts=BASE_TS + 56.0)
    assert not completed[0] and completed[1] == "log request already completed"

    assert store.apply_status("evse-1", {"status": "Uploading", "requestId": 5}, now_ts=BASE_TS + 60.0)[0]
    assert store.request_log("evse-1", _log_payload(6), now_ts=BASE_TS + 70.0)[0] == "AcceptedCanceled"
    finished_cancel = store.apply_status(
        "evse-1", {"status": "AcceptedCanceled", "requestId": 5}, now_ts=BASE_TS + 75.0
    )
    assert finished_cancel[0] and finished_cancel[2] is not None and finished_cancel[2]["status"] == "AcceptedCanceled"
    stale_upload = store.apply_status("evse-1", {"status": "Uploaded", "requestId": 5}, now_ts=BASE_TS + 76.0)
    assert not stale_upload[0] and stale_upload[1] == "log request already completed"


def test_ws_log_actions_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    invalid = _ws(core, "evse-1", "lg-1", "GetLog", _log_payload(log_type="AuditLog"))
    assert invalid == [3, "lg-1", {"status": "Rejected"}]
    assert any("OCPP 2.0.1 GetLog rejected (unsupported logType)." in a.message for a in core.alerts)
    rejected_log = next(entry for entry in core.ocpp_log if entry["action"] == "GetLog")
    assert rejected_log["payload"] == {"status": "Rejected", "reason": "unsupported logType"}

    accepted = _ws(core, "evse-1", "lg-2", "GetLog", _log_payload(4, "SecurityLog"))
    assert accepted == [3, "lg-2", {"status": "Accepted", "filename": "securitylog-4.log"}]
    assert any("OCPP 2.0.1 GetLog accepted (request 4, SecurityLog)." in a.message for a in core.alerts)
    accepted_log = next(
        entry for entry in core.ocpp_log if entry["action"] == "GetLog" and entry["payload"].get("requestId") == 4
    )
    assert accepted_log["payload"]["status"] == "Accepted"
    assert accepted_log["payload"]["logType"] == "SecurityLog"
    assert accepted_log["payload"]["remoteLocation"] == REMOTE
    assert accepted_log["payload"]["filename"] == "securitylog-4.log"
    assert accepted_log["payload"]["canceledRequestId"] is None

    uploading = _ws(core, "evse-1", "lg-3", "LogStatusNotification", {"status": "Uploading", "requestId": 4})
    assert uploading == [3, "lg-3", {}]
    assert any("OCPP 2.0.1 log upload Uploading (request 4)." in a.message for a in core.alerts)
    assert any(
        entry["action"] == "LogStatusNotification" and entry["payload"] == {"status": "Uploading", "requestId": 4}
        for entry in core.ocpp_log
    )

    canceled = _ws(core, "evse-1", "lg-4", "GetLog", _log_payload(5, "DiagnosticsLog"))
    assert canceled == [3, "lg-4", {"status": "AcceptedCanceled", "filename": "diagnosticslog-5.log"}]
    assert any("OCPP 2.0.1 GetLog canceled previous request 4." in a.message for a in core.alerts)
    assert any("OCPP 2.0.1 GetLog accepted (request 5, DiagnosticsLog)." in a.message for a in core.alerts)

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["logs"]
    assert summary["count"] == 2 and summary["active"]["requestId"] == 5
    assert [job["requestId"] for job in summary["jobs"]] == [4, 5]
    assert summary["jobs"][0]["status"] == "AcceptedCanceled" and summary["jobs"][1]["status"] == "Accepted"
    assert summary["jobs"][0]["active"] is False and summary["jobs"][1]["active"] is True
    assert summary["jobs"][0]["completedAt"] is not None and summary["jobs"][1]["completedAt"] is None

    uploaded = _ws(core, "evse-1", "lg-5", "LogStatusNotification", {"status": "Uploaded", "requestId": 5})
    assert uploaded == [3, "lg-5", {}]
    assert any("OCPP 2.0.1 log upload Uploaded (request 5)." in a.message for a in core.alerts)
    idle = _ws(core, "evse-1", "lg-6", "LogStatusNotification", {"status": "Idle"})
    assert idle == [3, "lg-6", {}]
    assert any("OCPP 2.0.1 log upload idle." in a.message for a in core.alerts)

    bogus = _ws(core, "evse-1", "lg-7", "LogStatusNotification", {"status": "Bogus"})
    assert bogus == [4, "lg-7", "FormationViolation", "unknown log status", {}]
    assert any("OCPP 2.0.1 log status rejected (unknown log status)." in a.message for a in core.alerts)
    orphan = _ws(core, "evse-1", "lg-8", "LogStatusNotification", {"status": "Uploaded", "requestId": 99})
    assert orphan == [4, "lg-8", "FormationViolation", "unknown log request id", {}]
    assert any("OCPP 2.0.1 log status rejected (unknown log request id)." in a.message for a in core.alerts)
    assert get_log_store(core).summary("evse-1")["active"] is None


def test_log_store_isolation_and_handler_fallback() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_log_store(core_a)
    assert store_a is get_log_store(core_a) and store_a is not get_log_store(core_b)

    started = _ws(core_a, "evse-1", "lg-iso-1", "GetLog", _log_payload(1))
    assert started[2] == {"status": "Accepted", "filename": "diagnosticslog-1.log"}
    assert store_a.summary("evse-1")["count"] == 1
    assert store_a.summary("evse-2")["count"] == 0
    assert get_log_store(core_b).summary("evse-1")["count"] == 0

    cross_notify = _ws(core_b, "evse-1", "lg-iso-2", "LogStatusNotification", {"status": "Uploading", "requestId": 1})
    assert cross_notify == [4, "lg-iso-2", "FormationViolation", "unknown log request id", {}]
    assert get_log_store(core_b).summary("evse-1")["count"] == 0
    assert store_a.summary("evse-1")["active"]["status"] == "Accepted"

    independent = _ws(core_a, "evse-2", "lg-iso-3", "GetLog", _log_payload(1, "SecurityLog"))
    assert independent[0] == 3 and independent[2]["status"] == "Accepted"
    assert store_a.summary("evse-2")["active"]["requestId"] == 1
    assert store_a.summary("evse-1")["active"]["requestId"] == 1

    fallback = json.loads(handle_log_action("evse-1", "lg-x", "NoSuchLogAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"
