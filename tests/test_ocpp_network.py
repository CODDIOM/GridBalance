"""Tests for OCPP 2.0.1 SetNetworkProfile validation, storage bounds and WS integration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_network as network_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_network import (
    NetworkProfileStore,
    get_network_store,
    handle_network_action,
)
from backend.ocpp_ws import process_ocpp_frame

BASE_TS = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _valid_profile(**overrides: Any) -> dict[str, Any]:
    profile: dict[str, Any] = {
        "ocppVersion": "OCPP20",
        "ocppInterface": "Wired0",
        "ocppTransport": "JSON",
        "ocppCsmsUrl": "wss://csms.gridbalance.local/ocpp",
        "messageTimeout": 30,
        "securityProfile": 2,
        "identity": "CP-001",
    }
    profile.update(overrides)
    return profile


def _payload(slot: Any = 1, **overrides: Any) -> dict[str, Any]:
    return {"configurationSlot": slot, "connectionData": _valid_profile(**overrides)}


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_set_network_profile_validation_and_secret_redaction() -> None:
    store = NetworkProfileStore()
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "payload must be an object"),
        ({}, "configurationSlot must be an integer between 1 and 32"),
        (_payload(slot=0), "configurationSlot must be an integer between 1 and 32"),
        (_payload(slot=33), "configurationSlot must be an integer between 1 and 32"),
        (_payload(slot=True), "configurationSlot must be an integer between 1 and 32"),
        (_payload(slot="1"), "configurationSlot must be an integer between 1 and 32"),
        ({"configurationSlot": 1}, "connectionData must be an object"),
        (_payload(ocppVersion="OCPP15"), "connectionData.ocppVersion must be OCPP16 or OCPP20"),
        (_payload(ocppInterface="Wired4"), "connectionData.ocppInterface is invalid"),
        (_payload(ocppTransport="XML"), "connectionData.ocppTransport must be JSON or SOAP"),
        (_payload(ocppCsmsUrl="http://csms.local"), "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"),
        (_payload(ocppCsmsUrl="ws://user:pass@csms.local"), "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"),
        (_payload(ocppCsmsUrl="ws://"), "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"),
        (_payload(ocppCsmsUrl="ws://csms.local:99999"), "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"),
        (_payload(ocppCsmsUrl="ws://csms.local/has space"), "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"),
        (_payload(ocppCsmsUrl="ws://csms.local/\x00"), "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"),
        (_payload(ocppCsmsUrl=123), "connectionData.ocppCsmsUrl must be a ws(s) URL without credentials"),
        (_payload(messageTimeout=0), "connectionData.messageTimeout must be an integer between 1 and 300"),
        (_payload(messageTimeout=301), "connectionData.messageTimeout must be an integer between 1 and 300"),
        (_payload(messageTimeout=True), "connectionData.messageTimeout must be an integer between 1 and 300"),
        (_payload(securityProfile=4), "connectionData.securityProfile must be an integer between 0 and 3"),
        (_payload(securityProfile=-1), "connectionData.securityProfile must be an integer between 0 and 3"),
        (_payload(identity=""), "connectionData.identity must be 1-64 safe characters"),
        (_payload(identity="x" * 65), "connectionData.identity must be 1-64 safe characters"),
        (_payload(basicAuth="creds"), "connectionData.basicAuth must be an object"),
        (_payload(basicAuth={"userName": "u"}), "connectionData.basicAuth.password must be 1-64 safe characters"),
        (_payload(basicAuth={"userName": "u", "password": "p\x01"}), "connectionData.basicAuth.password must be 1-64 safe characters"),
        (_payload(vpn="tunnel"), "connectionData.vpn must be an object"),
        (_payload(vpn={"server": ""}), "connectionData.vpn.server must be 1-128 safe characters"),
        (_payload(vpn={"server": "vpn.local", "user": ""}), "connectionData.vpn.user must be 1-64 safe characters"),
        (_payload(vpn={"server": "vpn.local", "group": "x" * 65}), "connectionData.vpn.group must be 1-64 safe characters"),
        (_payload(vpn={"server": "vpn.local", "password": "\x7f"}), "connectionData.vpn.password must be 1-64 safe characters"),
        (_payload(vpn={"server": "vpn.local", "key": ""}), "connectionData.vpn.key must be 1-64 safe characters"),
    ]
    for payload, expected_reason in bad_payloads:
        status, record, reason = store.set_profile("evse-1", payload, now_ts=BASE_TS)
        assert status == "Invalid" and record is None and expected_reason in reason, payload
    assert store.summary("evse-1") == {
        "slotCount": 0,
        "activeSlot": None,
        "slots": [],
        "count": 0,
        "last": None,
        "history": [],
    }

    full = {
        "configurationSlot": 5,
        "connectionData": _valid_profile(
            ocppVersion="OCPP16",
            ocppInterface="Wireless3",
            ocppTransport="SOAP",
            ocppCsmsUrl="ws://csms.local:8080/ocpp16",
            messageTimeout=300,
            securityProfile=3,
            basicAuth={"userName": "charger", "password": "super-secret-password"},
            vpn={"server": "vpn.gridbalance.local", "user": "cp1", "group": "fleet", "password": "vpn-secret", "key": "vpn-key-secret"},
        ),
    }
    status, record, reason = store.set_profile("evse-1", full, now_ts=BASE_TS)
    assert status == "Accepted" and reason == "" and record is not None
    assert record == {
        "sequence": 1,
        "replaced": False,
        "configurationSlot": 5,
        "ocppVersion": "OCPP16",
        "ocppInterface": "Wireless3",
        "ocppTransport": "SOAP",
        "ocppCsmsUrl": "ws://csms.local:8080/ocpp16",
        "messageTimeout": 300,
        "securityProfile": 3,
        "identity": "CP-001",
        "basicAuth": {"userName": "charger", "passwordSet": True},
        "vpn": {
            "server": "vpn.gridbalance.local",
            "user": "cp1",
            "group": "fleet",
            "passwordSet": True,
            "keySet": True,
        },
        "timestamp": _iso(BASE_TS),
    }
    serialized = json.dumps(store.summary("evse-1"))
    assert "super-secret-password" not in serialized and "vpn-secret" not in serialized and "vpn-key-secret" not in serialized

    minimal = _payload(slot=6, identity=None)
    status, record, _ = store.set_profile("evse-1", minimal, now_ts=BASE_TS + 1.0)
    assert status == "Accepted" and record is not None
    assert record["identity"] is None and record["basicAuth"] is None and record["vpn"] is None
    assert record["sequence"] == 2 and record["replaced"] is False


def test_network_profile_capacity_history_and_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(network_module, "MAX_PROFILES_PER_EVSE", 3)
    monkeypatch.setattr(network_module, "MAX_HISTORY_PER_EVSE", 2)
    store = NetworkProfileStore()

    first = store.set_profile("evse-1", _payload(slot=10), now_ts=BASE_TS)
    second = store.set_profile("evse-1", _payload(slot=2), now_ts=BASE_TS + 1.0)
    third = store.set_profile("evse-1", _payload(slot=1), now_ts=BASE_TS + 2.0)
    assert first[0] == second[0] == third[0] == "Accepted"
    assert first[1] is not None and second[1] is not None and third[1] is not None
    assert first[1]["sequence"] == 1 and second[1]["sequence"] == 2 and third[1]["sequence"] == 3

    before = store.summary("evse-1")
    assert before["slotCount"] == 3 and before["activeSlot"] == 1
    assert [slot["configurationSlot"] for slot in before["slots"]] == [1, 2, 10]
    assert before["count"] == 2
    assert [item["sequence"] for item in before["history"]] == [3, 2]
    assert before["slots"][1]["updatedAt"] == _iso(BASE_TS + 1.0)

    overflow = store.set_profile("evse-1", _payload(slot=18), now_ts=BASE_TS + 3.0)
    assert overflow[0] == "Rejected" and overflow[1] is None
    assert f"network profile capacity ({network_module.MAX_PROFILES_PER_EVSE} slots) reached" in overflow[2]
    assert store.summary("evse-1")["slotCount"] == 3
    assert store.summary("evse-1")["count"] == 2

    replaced = store.set_profile("evse-1", _payload(slot=2, securityProfile=0), now_ts=BASE_TS + 4.0)
    assert replaced[0] == "Accepted" and replaced[1] is not None
    assert replaced[1]["replaced"] is True and replaced[1]["sequence"] == 4
    assert replaced[1]["securityProfile"] == 0

    invalid = store.set_profile("evse-1", {"configurationSlot": 2}, now_ts=BASE_TS + 5.0)
    assert invalid[0] == "Invalid" and invalid[1] is None

    summary = store.summary("evse-1")
    assert summary["slotCount"] == 3 and summary["activeSlot"] == 1
    assert [slot["configurationSlot"] for slot in summary["slots"]] == [1, 2, 10]
    assert summary["count"] == 2
    assert [item["sequence"] for item in summary["history"]] == [4, 3]
    assert summary["last"] is not None and summary["last"]["sequence"] == 4

    other = store.set_profile("evse-2", _payload(slot=1), now_ts=BASE_TS + 6.0)
    assert other[0] == "Accepted" and other[1] is not None and other[1]["sequence"] == 1
    assert store.summary("evse-2")["slotCount"] == 1 and store.summary("evse-2")["activeSlot"] == 1
    assert store.summary("evse-3") == {
        "slotCount": 0,
        "activeSlot": None,
        "slots": [],
        "count": 0,
        "last": None,
        "history": [],
    }


def test_ws_set_network_profile_alerts_logs_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    accepted = _ws(core, "evse-1", "np-1", "SetNetworkProfile", _payload(slot=2, securityProfile=2))
    assert accepted == [3, "np-1", {"status": "Accepted"}]
    info_alert = core.alerts[0]
    assert info_alert.severity == "info"
    assert info_alert.message == "OCPP 2.0.1 SetNetworkProfile accepted (slot 2, OCPP20)."
    accepted_logs = [
        entry
        for entry in core.ocpp_log
        if entry["action"] == "SetNetworkProfile" and entry["payload"].get("status") == "Accepted"
    ]
    assert len(accepted_logs) == 1
    assert accepted_logs[0]["payload"] == {
        "status": "Accepted",
        "configurationSlot": 2,
        "replaced": False,
        "ocppVersion": "OCPP20",
        "ocppInterface": "Wired0",
        "ocppTransport": "JSON",
        "securityProfile": 2,
    }

    weak = _ws(core, "evse-1", "np-2", "SetNetworkProfile", _payload(slot=1, securityProfile=0))
    assert weak == [3, "np-2", {"status": "Accepted"}]
    warning_alert = core.alerts[0]
    assert warning_alert.severity == "warning"
    assert warning_alert.message == "OCPP 2.0.1 SetNetworkProfile accepted (slot 1, OCPP20)."

    rejected = _ws(core, "evse-1", "np-3", "SetNetworkProfile", {"configurationSlot": 99, "connectionData": _valid_profile()})
    assert rejected == [
        4,
        "np-3",
        "FormationViolation",
        "configurationSlot must be an integer between 1 and 32",
        {},
    ]
    rejected_alert = core.alerts[0]
    assert rejected_alert.severity == "warning"
    assert rejected_alert.message == (
        "OCPP 2.0.1 SetNetworkProfile rejected (configurationSlot must be an integer between 1 and 32)."
    )
    rejected_logs = [
        entry
        for entry in core.ocpp_log
        if entry["action"] == "SetNetworkProfile" and entry["payload"].get("status") == "Rejected"
    ]
    assert len(rejected_logs) == 1
    assert rejected_logs[0]["payload"]["reason"] == "configurationSlot must be an integer between 1 and 32"

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    summary = model["network_profiles"]
    assert summary["slotCount"] == 2 and summary["activeSlot"] == 1
    assert [slot["configurationSlot"] for slot in summary["slots"]] == [1, 2]
    assert summary["count"] == 2
    assert [item["sequence"] for item in summary["history"]] == [2, 1]
    assert summary["last"]["configurationSlot"] == 1 and summary["last"]["securityProfile"] == 0
    assert "password" not in json.dumps(model).lower().replace("passwordset", "")


def test_ws_network_capacity_rejection_and_secret_safety() -> None:
    core = ControlCoreState(db_path=":memory:")
    secret_payload = _payload(
        slot=1,
        basicAuth={"userName": "charger", "password": "top-secret-pass"},
        vpn={"server": "vpn.local", "password": "vpn-pass", "key": "vpn-key"},
    )
    first = _ws(core, "evse-1", "np-s1", "SetNetworkProfile", secret_payload)
    assert first == [3, "np-s1", {"status": "Accepted"}]
    dumped = json.dumps(
        [entry["payload"] for entry in core.ocpp_log] + [alert.message for alert in core.alerts]
    )
    assert "top-secret-pass" not in dumped and "vpn-pass" not in dumped and "vpn-key" not in dumped
    model_summary = get_network_store(core).summary("evse-1")
    assert model_summary["slots"][0]["basicAuth"] == {"userName": "charger", "passwordSet": True}
    assert model_summary["slots"][0]["vpn"] == {
        "server": "vpn.local",
        "user": None,
        "group": None,
        "passwordSet": True,
        "keySet": True,
    }

    for index in range(2, 17):
        reply = _ws(core, "evse-1", f"np-fill-{index}", "SetNetworkProfile", _payload(slot=index))
        assert reply == [3, f"np-fill-{index}", {"status": "Accepted"}]
    capacity = _ws(core, "evse-1", "np-over", "SetNetworkProfile", _payload(slot=17))
    assert capacity == [3, "np-over", {"status": "Rejected"}]
    capacity_alert = core.alerts[0]
    assert capacity_alert.severity == "warning"
    assert capacity_alert.message == (
        f"OCPP 2.0.1 SetNetworkProfile rejected (network profile capacity ({network_module.MAX_PROFILES_PER_EVSE} slots) reached)."
    )
    assert get_network_store(core).summary("evse-1")["slotCount"] == network_module.MAX_PROFILES_PER_EVSE

    replace = _ws(core, "evse-1", "np-replace", "SetNetworkProfile", _payload(slot=16, securityProfile=3))
    assert replace == [3, "np-replace", {"status": "Accepted"}]
    assert core.alerts[0].severity == "info"

    second_evse = _ws(core, "evse-2", "np-e2", "SetNetworkProfile", _payload(slot=1))
    assert second_evse == [3, "np-e2", {"status": "Accepted"}]
    assert get_network_store(core).summary("evse-2")["slotCount"] == 1


def test_network_store_isolation_and_handler_fallback() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_network_store(core_a)
    assert store_a is get_network_store(core_a) and store_a is not get_network_store(core_b)

    first = _ws(core_a, "evse-1", "np-iso-1", "SetNetworkProfile", _payload(slot=1))
    assert first == [3, "np-iso-1", {"status": "Accepted"}]
    second = _ws(core_a, "evse-2", "np-iso-2", "SetNetworkProfile", _payload(slot=1))
    assert second == [3, "np-iso-2", {"status": "Accepted"}]
    assert store_a.summary("evse-1")["history"][0]["sequence"] == 1
    assert store_a.summary("evse-2")["history"][0]["sequence"] == 1
    assert get_network_store(core_b).summary("evse-1") == {
        "slotCount": 0,
        "activeSlot": None,
        "slots": [],
        "count": 0,
        "last": None,
        "history": [],
    }

    fallback = json.loads(handle_network_action("evse-1", "np-x", "NoSuchNetworkAction", {}, core_a))
    assert fallback[0] == 4 and fallback[2] == "NotImplemented"

    invalid_b = _ws(core_b, "evse-1", "np-iso-3", "SetNetworkProfile", {"configurationSlot": 1})
    assert invalid_b[0] == 4 and invalid_b[2] == "FormationViolation"
    assert store_a.summary("evse-1")["slotCount"] == 1
    assert core_b.alerts[0].message == "OCPP 2.0.1 SetNetworkProfile rejected (connectionData must be an object)."
