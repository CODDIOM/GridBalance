"""Tests for OCPP 2.0.1 signed firmware update validation, lifecycle and WS integration."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_firmware as firmware_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_firmware import (
    DEFAULT_FIRMWARE_VERSION,
    FIRMWARE_FAILURE_STATUSES,
    MAX_HISTORY,
    FirmwareStore,
    get_firmware_store,
    parse_version,
    validate_update,
)
from backend.ocpp_security import firmware_manifest_signature
from backend.ocpp_ws import process_ocpp_frame

SHA_A = "a" * 64
SHA_B = "b" * 64
LOCATION = "https://firmware.example.com/gridbalance-ac32.bin"


def _manifest(
    version: str = "v3.96.0",
    location: str = LOCATION,
    sha: str = SHA_A,
    signature: str | None = None,
    nested: bool = True,
    allow_downgrade: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    sig = signature if signature is not None else firmware_manifest_signature(version, sha, location)
    firmware: dict[str, Any] = {
        "location": location,
        "version": version,
        "sha256": sha,
        "signature": sig,
    }
    if allow_downgrade:
        firmware["allowDowngrade"] = True
    if nested:
        return {"firmware": firmware, "requestId": 7, **extra}
    return {**firmware, "requestId": 7, **extra}


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_parse_version_and_manifest_validation() -> None:
    assert parse_version("v3.96.0") == (3, 96, 0, 0)
    assert parse_version("3.10") == (3, 10, 0, 0)
    assert parse_version("V4") == (4, 0, 0, 0)
    assert parse_version("v3.96.0.1") == (3, 96, 0, 1)
    for bad in (None, "", "abc", "3.96.0-beta", "1.2.3.4.5", 396, "v" + "1" * 33):
        assert parse_version(bad) is None

    ok, reason, manifest = validate_update(_manifest(), DEFAULT_FIRMWARE_VERSION)
    assert ok and reason == "" and manifest is not None
    assert manifest["version"] == "v3.96.0" and manifest["location"] == LOCATION
    assert manifest["sha256"] == SHA_A and manifest["signature"] == firmware_manifest_signature("v3.96.0", SHA_A, LOCATION)
    assert manifest["requestId"] == 7
    flat_ok, _, flat_manifest = validate_update(_manifest(nested=False), DEFAULT_FIRMWARE_VERSION)
    assert flat_ok and flat_manifest is not None and flat_manifest["version"] == "v3.96.0"

    # Nested payload with uppercase SHA/signature and ISO schedule fields is accepted and normalised.
    upper_nested = _manifest(nested=True, sha=SHA_B.upper())
    upper_nested["firmware"]["signature"] = str(upper_nested["firmware"]["signature"]).upper()
    upper_nested["firmware"]["retrieveDateTime"] = "2030-01-01T00:00:00Z"
    upper_nested["firmware"]["installDateTime"] = "2030-01-01T01:00:00Z"
    ok, _, manifest = validate_update(upper_nested, DEFAULT_FIRMWARE_VERSION)
    assert ok and manifest is not None and manifest["sha256"] == SHA_B and manifest["signature"].islower()

    bad_payloads: list[Any] = [
        "not-an-object",
        {},
        {"firmware": {"version": "v3.96.0", "sha256": SHA_A}},
        _manifest(location="file:///etc/passwd"),
        _manifest(location="javascript:alert(1)"),
        _manifest(location="https://fw.example.com/" + "a" * 500),
        _manifest(location="https://fw.example.com/a\x01b"),
        _manifest(version="version-96"),
        _manifest(version="v3.32.0"),
        _manifest(version="3.32"),
        _manifest(version="v3.31.9"),
        _manifest(sha="abc"),
        _manifest(sha="z" * 64),
        _manifest(signature=""),
        _manifest(signature="0" * 64),
    ]
    bad_payloads[1] = {"firmware": {"location": LOCATION, "version": "v3.96.0", "sha256": SHA_A, "signature": "x"}}
    # Signature bound to another location/version must not verify.
    wrong_loc = _manifest()
    wrong_loc["firmware"]["location"] = "https://evil.example.com/other.bin"
    bad_payloads.append(wrong_loc)
    wrong_ver = _manifest()
    wrong_ver["firmware"]["version"] = "v4.00.0"
    bad_payloads.append(wrong_ver)
    bad_iso = _manifest()
    bad_iso["firmware"]["retrieveDateTime"] = "tomorrow"
    bad_payloads.append(bad_iso)
    for bad in bad_payloads:
        ok, reason, manifest = validate_update(bad, DEFAULT_FIRMWARE_VERSION)
        assert not ok and manifest is None and reason, bad

    # Downgrade is rejected by default and allowed only with an explicit flag.
    ok, reason, _ = validate_update(_manifest(version="v3.31.9"), DEFAULT_FIRMWARE_VERSION)
    assert not ok and "downgrade" in reason
    ok, _, manifest = validate_update(_manifest(version="v3.31.9", allow_downgrade=True), DEFAULT_FIRMWARE_VERSION)
    assert ok and manifest is not None and manifest["version"] == "v3.31.9"


def test_firmware_store_lifecycle_and_history_bound() -> None:
    store = FirmwareStore()
    summary = store.summary("evse-1")
    assert summary["currentVersion"] == DEFAULT_FIRMWARE_VERSION
    assert summary["status"] == "Idle" and summary["pending"] is None and summary["history"] == []

    status, reason, manifest = store.schedule_update("evse-1", _manifest(), now_ts=1_800_000_000.0)
    assert status == "Accepted" and reason == "" and manifest is not None
    summary = store.summary("evse-1")
    assert summary["currentVersion"] == DEFAULT_FIRMWARE_VERSION
    assert summary["status"] == "Downloading"
    assert summary["pending"] is not None and summary["pending"]["version"] == "v3.96.0"
    assert summary["history"][-1]["status"] == "UpdateFirmware" and summary["updatedAt"] == "2027-01-15T08:00:00Z"

    for idx, state_name in enumerate(("Downloaded", "SignatureVerified", "Installing")):
        ok, err = store.apply_status("evse-1", {"status": state_name}, now_ts=1_800_000_001.0 + idx)
        assert ok and err == ""
        assert store.summary("evse-1")["status"] == state_name
        assert store.current_version("evse-1") == DEFAULT_FIRMWARE_VERSION

    ok, err = store.apply_status("evse-1", {"status": "Installed"}, now_ts=1_800_000_010.0)
    assert ok and err == ""
    summary = store.summary("evse-1")
    assert summary["currentVersion"] == "v3.96.0"
    assert summary["status"] == "Installed" and summary["pending"] is None
    assert store.current_version("evse-1") == "v3.96.0"
    assert [item["status"] for item in summary["history"]] == [
        "UpdateFirmware",
        "Downloaded",
        "SignatureVerified",
        "Installing",
        "Installed",
    ]

    for idx in range(1, 13):
        version = f"v4.0.{idx}"
        assert store.schedule_update("evse-1", _manifest(version=version), now_ts=1_800_000_100.0 + idx)[0] == "Accepted"
        assert store.apply_status("evse-1", {"status": "Downloaded"}, now_ts=1_800_000_100.5 + idx)[0] is True
        assert store.apply_status("evse-1", {"status": "Installed"}, now_ts=1_800_000_100.7 + idx)[0] is True
    bounded = store.summary("evse-1")
    assert len(bounded["history"]) == MAX_HISTORY
    assert bounded["currentVersion"] == "v4.0.12"


def test_firmware_store_failures_and_install_reverification(monkeypatch: pytest.MonkeyPatch) -> None:
    store = FirmwareStore()
    ok, reason = store.apply_status("evse-1", {"status": "Installed"})
    assert not ok and "no pending" in reason
    assert store.current_version("evse-1") == DEFAULT_FIRMWARE_VERSION
    assert store.summary("evse-1")["history"][-1]["status"] == "Rejected"

    for bad in ({"status": "Bogus"}, {"status": None}, {}):
        ok, reason = store.apply_status("evse-1", bad)
        assert not ok and reason == "unknown firmware status"
    assert store.apply_status("evse-1", "not-a-dict") == (False, "payload must be an object")
    assert store.current_version("evse-1") == DEFAULT_FIRMWARE_VERSION

    # Download/install failure clears the pending hold and keeps the running version.
    assert store.schedule_update("evse-1", _manifest(version="v3.97.0"))[0] == "Accepted"
    ok, reason = store.apply_status("evse-1", {"status": "DownloadFailed"})
    assert ok and reason == ""
    summary = store.summary("evse-1")
    assert summary["status"] == "DownloadFailed" and summary["pending"] is None
    assert summary["currentVersion"] == DEFAULT_FIRMWARE_VERSION
    assert "DownloadFailed" in FIRMWARE_FAILURE_STATUSES

    # A new update can be scheduled after a failure.
    assert store.schedule_update("evse-1", _manifest(version="v3.98.0"))[0] == "Accepted"
    assert store.summary("evse-1")["pending"]["version"] == "v3.98.0"

    # Signature is re-verified at install time: a tampered pending manifest never advances.
    monkeypatch.setattr(firmware_module, "verify_firmware_signature", lambda *args, **kwargs: False)
    ok, reason = store.apply_status("evse-1", {"status": "Installed"})
    assert ok and reason == "InvalidSignature"
    summary = store.summary("evse-1")
    assert summary["status"] == "InvalidSignature" and summary["pending"] is None
    assert summary["currentVersion"] == DEFAULT_FIRMWARE_VERSION
    assert summary["history"][-1]["status"] == "InvalidSignature"


def test_ws_update_firmware_lifecycle_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    accepted = _ws(core, "evse-1", "fw-1", "UpdateFirmware", _manifest())
    assert accepted == [3, "fw-1", {"status": "Accepted"}]
    assert any("UpdateFirmware accepted (v3.96.0)." in a.message for a in core.alerts)
    assert any(entry["action"] == "UpdateFirmware" and entry["evse_id"] == "evse-1" for entry in core.ocpp_log)
    pending_summary = get_firmware_store(core).summary("evse-1")
    assert pending_summary["status"] == "Downloading" and pending_summary["pending"]["version"] == "v3.96.0"

    prev_core = app.state.core
    app.state.core = core
    try:
        client = TestClient(app)
        before = client.get("/api/evse/evse-1/ocpp201").json()
        assert before["chargingStation"]["firmwareVersion"] == DEFAULT_FIRMWARE_VERSION
        assert before["firmware"]["status"] == "Downloading"
        assert before["firmware"]["pending"]["sha256"] == SHA_A
    finally:
        app.state.core = prev_core

    for idx, state_name in enumerate(("Downloaded", "SignatureVerified", "Installing")):
        reply = _ws(core, "evse-1", f"fw-s{idx}", "FirmwareStatusNotification", {"status": state_name})
        assert reply == [3, f"fw-s{idx}", {}]
    installed = _ws(core, "evse-1", "fw-install", "FirmwareStatusNotification", {"status": "Installed"})
    assert installed == [3, "fw-install", {}]
    assert any("firmware installed (v3.96.0)." in a.message for a in core.alerts)
    assert get_firmware_store(core).current_version("evse-1") == "v3.96.0"

    app.state.core = core
    try:
        after = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    assert after["chargingStation"]["firmwareVersion"] == "v3.96.0"
    assert after["firmware"]["currentVersion"] == "v3.96.0"
    assert after["firmware"]["status"] == "Installed" and after["firmware"]["pending"] is None
    assert after["firmware"]["history"][-1]["status"] == "Installed"
    # Re-installing the same version is rejected and leaves the running version untouched.
    same = _ws(core, "evse-1", "fw-same", "UpdateFirmware", _manifest())
    assert same[2] == {"status": "Rejected"}
    assert any("UpdateFirmware rejected (firmware v3.96.0 is already installed)." in a.message for a in core.alerts)
    assert get_firmware_store(core).current_version("evse-1") == "v3.96.0"
    tampered = _manifest(version="v3.97.0", signature="f" * 64)
    rejected = _ws(core, "evse-1", "fw-tamper", "UpdateFirmware", tampered)
    assert rejected[2] == {"status": "Rejected"}
    assert get_firmware_store(core).summary("evse-1")["pending"] is None


def test_ws_downgrade_and_firmware_failure_paths() -> None:
    core = ControlCoreState(db_path=":memory:")
    assert _ws(core, "evse-1", "dg-1", "UpdateFirmware", _manifest(version="v3.96.0"))[2] == {"status": "Accepted"}
    assert _ws(core, "evse-1", "dg-2", "FirmwareStatusNotification", {"status": "Installed"})[2] == {}
    assert get_firmware_store(core).current_version("evse-1") == "v3.96.0"

    downgrade = _ws(core, "evse-1", "dg-3", "UpdateFirmware", _manifest(version="v3.95.0"))
    assert downgrade[2] == {"status": "Rejected"}
    assert any("UpdateFirmware rejected (firmware downgrade v3.96.0 -> v3.95.0 is not allowed)." in a.message for a in core.alerts)
    allowed = _ws(core, "evse-1", "dg-4", "UpdateFirmware", _manifest(version="v3.95.0", allow_downgrade=True))
    assert allowed[2] == {"status": "Accepted"}
    assert _ws(core, "evse-1", "dg-5", "FirmwareStatusNotification", {"status": "Installed"})[2] == {}
    assert get_firmware_store(core).current_version("evse-1") == "v3.95.0"

    assert _ws(core, "evse-1", "dg-6", "UpdateFirmware", _manifest(version="v3.97.0"))[2] == {"status": "Accepted"}
    failed = _ws(core, "evse-1", "dg-7", "FirmwareStatusNotification", {"status": "InstallationFailed"})
    assert failed == [3, "dg-7", {}]
    assert any("firmware update failed (InstallationFailed)." in a.message for a in core.alerts)
    summary = get_firmware_store(core).summary("evse-1")
    assert summary["currentVersion"] == "v3.95.0" and summary["pending"] is None
    assert summary["status"] == "InstallationFailed"

    invalid = _ws(core, "evse-1", "dg-8", "FirmwareStatusNotification", {"status": "Bogus"})
    assert invalid[0] == 4 and invalid[2] == "FormationViolation"
    assert any("firmware status rejected (unknown firmware status)." in a.message for a in core.alerts)
    orphan = _ws(core, "evse-1", "dg-9", "FirmwareStatusNotification", {"status": "Installed"})
    assert orphan[0] == 4 and orphan[1] == "dg-9" and orphan[2] == "FormationViolation"
    assert orphan[3] == "no pending firmware update"
    assert any("firmware status rejected (no pending firmware update)." in a.message for a in core.alerts)


def test_firmware_store_isolation_and_signature_helper() -> None:
    sig = firmware_manifest_signature("v3.96.0", SHA_A, LOCATION)
    assert sig == firmware_manifest_signature("v3.96.0", SHA_A.upper(), LOCATION)
    assert sig != firmware_manifest_signature("v3.96.1", SHA_A, LOCATION)
    assert sig != firmware_manifest_signature("v3.96.0", SHA_B, LOCATION)
    assert sig != firmware_manifest_signature("v3.96.0", SHA_A, LOCATION + "?x=1")

    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_firmware_store(core_a)
    store_b = get_firmware_store(core_b)
    assert store_a is get_firmware_store(core_a) and store_a is not store_b
    assert store_a.schedule_update("evse-1", _manifest())[0] == "Accepted"
    assert store_a.apply_status("evse-1", {"status": "Installed"})[0] is True
    assert store_a.current_version("evse-1") == "v3.96.0"
    # Other EVSEs on the same core and other cores keep their own default firmware.
    assert store_a.current_version("evse-2") == DEFAULT_FIRMWARE_VERSION
    assert store_b.current_version("evse-1") == DEFAULT_FIRMWARE_VERSION
    assert store_b.summary("evse-1")["pending"] is None
