"""Tests for OCPP 2.0.1 local authorization list, token statuses and transaction enforcement."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_auth import LocalAuthStore, get_auth_store, require_local_auth
from backend.ocpp_ws import process_ocpp_frame


def _entry(token: str, status: str = "Accepted", expiry: str | None = None, type_: str = "ISO14443") -> dict[str, Any]:
    info: dict[str, Any] = {"status": status}
    if expiry is not None:
        info["cacheExpiryDateTime"] = expiry
    return {"idToken": {"idToken": token, "type": type_}, "idTokenInfo": info}


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: dict[str, Any]) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_send_local_list_validates_payloads_and_version_monotonic() -> None:
    store = LocalAuthStore()
    ok, detail = store.send_local_list(
        {"version": 1, "updateType": "Full", "localAuthorizationList": [_entry("TAG-OK"), _entry("TAG-BLOCKED", "Blocked")]}
    )
    assert ok == "Accepted" and detail["entries"] == 2 and store.version == 1
    summary = store.summary("evse-1")
    assert summary["version"] == 1 and summary["entries"] == 2 and summary["blocked"] == 1

    assert store.send_local_list({"version": 1, "updateType": "Full", "localAuthorizationList": []})[0] == "VersionMismatch"
    assert store.send_local_list({"version": 0, "updateType": "Full", "localAuthorizationList": []})[0] == "Failed"
    assert store.send_local_list({"version": "2", "updateType": "Full", "localAuthorizationList": []})[0] == "Failed"
    assert store.send_local_list({"version": 2, "updateType": "Partial", "localAuthorizationList": []})[0] == "NotSupported"
    assert store.send_local_list({"version": 2, "updateType": "Full", "localAuthorizationList": "nope"})[0] == "Failed"
    assert store.send_local_list({"version": 2, "updateType": "Full", "localAuthorizationList": [_entry("TAG-X", "Unknown")]})[0] == "Failed"
    assert store.send_local_list({"version": 2, "updateType": "Full", "localAuthorizationList": [_entry("TAG-X", expiry="bad")]})[0] == "Failed"
    assert store.send_local_list({"version": 2, "updateType": "Full", "localAuthorizationList": [_entry("A"), _entry("A")]})[0] == "Failed"
    assert store.send_local_list({"version": 2, "updateType": "Full", "localAuthorizationList": [_entry("X" * 65)]})[0] == "Failed"
    assert store.send_local_list("not-a-dict")[0] == "Failed"
    # Failed payloads never advance the version or mutate the stored list.
    assert store.version == 1 and store.summary("evse-1")["entries"] == 2


def test_authorize_resolves_status_and_expiry_and_supports_strict_mode(monkeypatch: Any) -> None:
    store = LocalAuthStore()
    assert store.authorize("ANY")[0] == "Accepted"
    assert store.authorize("ANY", strict=True)[0] == "Invalid"
    assert require_local_auth() is False
    monkeypatch.setenv("GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH", "1")
    assert require_local_auth() is True
    assert store.authorize("ANY")[0] == "Invalid"

    status, _ = store.send_local_list(
        {
            "version": 1,
            "updateType": "Full",
            "localAuthorizationList": [
                _entry("TAG-OK"),
                _entry("TAG-BLOCKED", "Blocked"),
                _entry("TAG-OLD", "Accepted", expiry="2000-01-01T00:00:00Z"),
                _entry("TAG-INVALID", "Invalid"),
                _entry("TAG-EXPIRING", "Accepted", expiry="2099-01-01T00:00:00Z"),
                {"idTag": "TAG-16", "idTagInfo": {"status": "Accepted", "expiryDate": "2099-01-01T00:00:00Z"}},
            ],
        }
    )
    assert status == "Accepted"
    assert store.summary("evse-1")["entries"] == 6
    assert store.authorize("TAG-OK")[0] == "Accepted"
    assert store.authorize("TAG-BLOCKED")[0] == "Blocked"
    assert store.authorize("TAG-OLD")[0] == "Expired"
    assert store.authorize("TAG-INVALID")[0] == "Invalid"
    assert store.authorize("TAG-16")[0] == "Accepted"
    assert store.authorize("UNKNOWN")[0] == "Invalid"
    assert store.authorize("TAG-EXPIRING", now_ts=4102444801.0)[0] == "Expired"


def test_differential_update_keeps_entries_and_full_replaces_or_clears() -> None:
    store = LocalAuthStore()
    assert store.send_local_list({"version": 1, "updateType": "Full", "localAuthorizationList": [_entry("A"), _entry("B")]})[0] == "Accepted"
    assert store.send_local_list(
        {"version": 2, "updateType": "Differential", "localAuthorizationList": [_entry("B", "Blocked"), _entry("C")]}
    )[0] == "Accepted"
    assert set(store.entries) == {"A", "B", "C"}
    assert store.authorize("A")[0] == "Accepted" and store.authorize("B")[0] == "Blocked"
    assert store.send_local_list({"version": 3, "updateType": "Full", "localAuthorizationList": [_entry("D")]})[0] == "Accepted"
    assert set(store.entries) == {"D"} and store.version == 3
    assert store.send_local_list({"version": 4, "updateType": "Full", "localAuthorizationList": []})[0] == "Accepted"
    assert store.entries == {} and store.version == 4
    assert store.authorize("UNKNOWN")[0] == "Accepted"


def test_ws_local_list_authorize_and_transaction_event_enforcement() -> None:
    core = ControlCoreState(db_path=":memory:")
    send = _ws(
        core,
        "evse-1",
        "ll-1",
        "SendLocalList",
        {
            "version": 1,
            "updateType": "Full",
            "localAuthorizationList": [_entry("TAG-OK", expiry="2099-01-01T00:00:00Z"), _entry("TAG-BLOCKED", "Blocked")],
        },
    )
    assert send[0] == 3 and send[2] == {"status": "Accepted"}
    version = _ws(core, "evse-1", "ll-2", "GetLocalListVersion", {})
    assert version[2]["version"] == 1 and version[2]["listVersion"] == 1

    ok_auth = _ws(core, "evse-1", "ll-3", "Authorize", {"idToken": {"idToken": "TAG-OK", "type": "ISO14443"}})
    assert ok_auth[2]["idTokenInfo"]["status"] == "Accepted"
    assert ok_auth[2]["idTokenInfo"]["cacheExpiryDateTime"] == "2099-01-01T00:00:00Z"
    blocked_auth = _ws(core, "evse-1", "ll-4", "Authorize", {"idToken": {"idToken": "TAG-BLOCKED", "type": "ISO14443"}})
    assert blocked_auth[2]["idTokenInfo"]["status"] == "Blocked"
    unknown_auth = _ws(core, "evse-1", "ll-5", "Authorize", {"idToken": {"idToken": "TAG-UNKNOWN", "type": "ISO14443"}})
    assert unknown_auth[2]["idTokenInfo"]["status"] == "Invalid"
    assert any("OCPP authorization rejected (Blocked) for TAG-BLOCKED." in a.message for a in core.alerts)

    # Blocked token cannot start a transaction (EVSE stays unplugged), accepted token can.
    blocked_tx = _ws(core, "evse-1", "ll-6", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "TAG-BLOCKED", "type": "ISO14443"}})
    assert blocked_tx[2]["idTokenInfo"]["status"] == "Blocked"
    assert core.evses["evse-1"].connected_vehicle is False
    ok_tx = _ws(core, "evse-1", "ll-7", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "TAG-OK", "type": "ISO14443"}})
    assert ok_tx[2]["idTokenInfo"]["status"] == "Accepted"
    assert core.evses["evse-1"].connected_vehicle is True
    end_tx = _ws(core, "evse-1", "ll-8", "TransactionEvent", {"eventType": "Ended"})
    assert end_tx[2]["totalCost"] == 0.0
    assert core.evses["evse-1"].connected_vehicle is False

    actions = {entry["action"] for entry in core.ocpp_log}
    assert {"SendLocalList", "GetLocalListVersion", "Authorize"}.issubset(actions)
    assert get_auth_store(core).summary("evse-1")["last_authorization"]["status"] == "Accepted"


def test_ws_strict_local_auth_rejects_tokens_with_empty_list(monkeypatch: Any) -> None:
    monkeypatch.setenv("GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH", "1")
    core = ControlCoreState(db_path=":memory:")
    reply = _ws(core, "evse-1", "strict-1", "Authorize", {"idToken": {"idToken": "UNLISTED", "type": "ISO14443"}})
    assert reply[2]["idTokenInfo"]["status"] == "Invalid"
    tx = _ws(core, "evse-1", "strict-2", "TransactionEvent", {"eventType": "Started", "idToken": {"idToken": "UNLISTED", "type": "ISO14443"}})
    assert tx[2]["idTokenInfo"]["status"] == "Invalid"
    assert core.evses["evse-1"].connected_vehicle is False
    assert any("OCPP authorization rejected (Invalid) for UNLISTED." in a.message for a in core.alerts)


def test_ocpp201_device_model_exposes_local_auth_summary() -> None:
    core = ControlCoreState(db_path=":memory:")
    _ws(core, "evse-1", "sum-1", "SendLocalList", {"version": 2, "updateType": "Full", "localAuthorizationList": [_entry("TAG-BLOCKED", "Blocked")]})
    _ws(core, "evse-1", "sum-2", "Authorize", {"idToken": {"idToken": "TAG-BLOCKED", "type": "ISO14443"}})
    prev_core = app.state.core
    app.state.core = core
    try:
        client = TestClient(app)
        body = client.get("/api/evse/evse-1/ocpp201").json()
        assert body["protocol"] == "ocpp2.0.1"
        auth = body["local_auth_list"]
        assert auth["version"] == 2 and auth["entries"] == 1 and auth["blocked"] == 1
        assert auth["last_authorization"]["token"] == "TAG-BLOCKED"
        assert auth["last_authorization"]["status"] == "Blocked"
    finally:
        app.state.core = prev_core
