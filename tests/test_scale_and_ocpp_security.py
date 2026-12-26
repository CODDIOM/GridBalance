"""Tests for OCPP 2.0.1 Security Profile 2 helpers and the hardware-free scale harness."""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import pytest

from backend.control_core import ControlCoreState
from backend.ocpp_security import (
    ReplayGuard,
    issue_certificate,
    sign_frame,
    validate_csr,
    verify_certificate,
    verify_frame_signature,
)
from backend.ocpp_ws import process_ocpp_frame
from backend.scale_harness import run_scale_case
from shared.config import APP_VERSION
from shared.models import AllocationMode

ROOT = Path(__file__).resolve().parent.parent
PEM_CSR = "-----BEGIN CERTIFICATE REQUEST-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A\n-----END CERTIFICATE REQUEST-----"


def test_csr_validation_and_certificate_roundtrip() -> None:
    assert validate_csr("MIIBIjANBgkqhkiG9w0BAQEF")[0] is True
    assert validate_csr(PEM_CSR)[0] is True
    assert validate_csr("")[0] is False
    assert validate_csr("abc")[0] is False
    assert validate_csr("not base64 !!!")[0] is False
    assert validate_csr("A" * 9000)[0] is False
    assert validate_csr(None)[0] is False

    cert = issue_certificate("evse-1", "MIIBIjANBgkqhkiG9w0BAQEF")
    assert cert["subject"] == "CN=evse-1"
    assert cert["signatureAlgorithm"] == "HS256"
    assert verify_certificate(cert) is True
    assert verify_certificate({**cert, "subject": "CN=evse-9"}) is False
    assert verify_certificate({**cert, "serial": "tampered"}) is False
    assert verify_certificate(cert, now=time.time() + 2 * 86400) is False
    assert verify_certificate({"serial": "incomplete"}) is False


def test_frame_signature_rejects_tamper_and_stale_frames() -> None:
    payload = {"chargePointModel": "Wallbox-Pro"}
    security = sign_frame("u-1", "BootNotification", payload)
    assert verify_frame_signature("u-1", "BootNotification", payload, security)[0] is True
    assert verify_frame_signature("u-1", "BootNotification", {"chargePointModel": "Evil"}, security)[0] is False
    assert verify_frame_signature("u-2", "BootNotification", payload, security)[0] is False
    assert verify_frame_signature("u-1", "Heartbeat", payload, security)[0] is False
    stale = sign_frame("u-1", "BootNotification", payload, timestamp=int(time.time()) - 900)
    assert verify_frame_signature("u-1", "BootNotification", payload, stale)[0] is False
    assert verify_frame_signature("u-1", "BootNotification", payload, {"alg": "none"})[0] is False


def test_replay_guard_is_per_evse_bounded_and_expires() -> None:
    guard = ReplayGuard(ttl_s=10.0, max_entries=2)
    assert guard.accept("evse-1", "uid:1", now=100.0) is True
    assert guard.accept("evse-1", "uid:1", now=101.0) is False
    assert guard.accept("evse-2", "uid:1", now=101.0) is True
    assert guard.accept("evse-1", "uid:2", now=102.0) is True
    assert guard.accept("evse-1", "uid:3", now=103.0) is True  # bounded: oldest entry evicted
    assert guard.accept("evse-1", "uid:1", now=104.0) is True
    assert guard.accept("evse-1", "uid:2", now=200.0) is True  # TTL expired
    guard.clear("evse-1")
    assert guard.accept("evse-1", "uid:2", now=200.0) is True


def test_ocpp_frame_replay_signature_and_signed_only_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    core = ControlCoreState(db_path=":memory:")
    monkeypatch.delenv("GRIDBALANCE_OCPP_REQUIRE_SIGNED", raising=False)

    first = json.dumps([2, "dup-1", "Heartbeat", {}])
    assert json.loads(process_ocpp_frame("evse-1", first, core) or "[]")[0] == 3
    duplicate = json.loads(process_ocpp_frame("evse-1", first, core) or "[]")
    assert duplicate[0] == 4 and duplicate[2] == "SecurityError"

    bad_sig = {"alg": "HS256", "timestamp": int(time.time()), "nonce": "a" * 16, "signature": "0" * 64}
    rejected = json.loads(
        process_ocpp_frame("evse-1", json.dumps([2, "sig-1", "Heartbeat", {}, bad_sig]), core) or "[]"
    )
    assert rejected[0] == 4 and "signature" in rejected[3].lower()

    signed = sign_frame("sig-2", "Heartbeat", {})
    accepted = json.loads(
        process_ocpp_frame("evse-1", json.dumps([2, "sig-2", "Heartbeat", {}, signed]), core) or "[]"
    )
    assert accepted[0] == 3 and accepted[1] == "sig-2"

    monkeypatch.setenv("GRIDBALANCE_OCPP_REQUIRE_SIGNED", "1")
    unsigned = json.loads(process_ocpp_frame("evse-1", json.dumps([2, "sig-3", "Heartbeat", {}]), core) or "[]")
    assert unsigned[0] == 4 and unsigned[2] == "SecurityError"
    monkeypatch.delenv("GRIDBALANCE_OCPP_REQUIRE_SIGNED")


def test_ocpp_certificate_actions_issue_and_verify_real_blobs() -> None:
    core = ControlCoreState(db_path=":memory:")
    bad_csr = json.loads(
        process_ocpp_frame("evse-1", json.dumps([2, "sc-bad", "SignCertificate", {"csr": "!!!"}]), core) or "[]"
    )
    assert bad_csr[2]["status"] == "Rejected"

    signed = json.loads(
        process_ocpp_frame(
            "evse-1",
            json.dumps([2, "sc-ok", "SignCertificate", {"csr": "MIIBIjANBgkqhkiG9w0BAQEF"}]),
            core,
        )
        or "[]"
    )
    assert signed[2]["status"] == "Accepted"
    station_cert_raw = signed[2]["certificate"]
    station_cert = json.loads(station_cert_raw)
    assert verify_certificate(station_cert) is True
    assert station_cert["certificateType"] == "ChargingStationCertificate"

    bundle_res = json.loads(
        process_ocpp_frame("evse-1", json.dumps([2, "iso-ok", "Get15118EVCertificate", {"action": "Install"}]), core)
        or "[]"
    )
    assert bundle_res[2]["status"] == "Accepted"
    bundle = json.loads(base64.b64decode(bundle_res[2]["exiResponse"]))
    assert verify_certificate(bundle["certificate"]) is True
    assert bundle["certificate"]["certificateType"] == "ContractCertificate"

    good_status = json.loads(
        process_ocpp_frame(
            "evse-1",
            json.dumps([2, "cs-good", "GetCertificateStatus", {"certificate": station_cert_raw}]),
            core,
        )
        or "[]"
    )
    good_ocsp = json.loads(base64.b64decode(good_status[2]["ocspResult"]))
    assert good_ocsp["certificateStatus"] == "Good"

    tampered = json.dumps({**station_cert, "subject": "CN=evse-9"})
    bad_status = json.loads(
        process_ocpp_frame(
            "evse-1", json.dumps([2, "cs-bad", "GetCertificateStatus", {"certificate": tampered}]), core
        )
        or "[]"
    )
    bad_ocsp = json.loads(base64.b64decode(bad_status[2]["ocspResult"]))
    assert bad_ocsp["certificateStatus"] == "Unknown"


def test_scale_harness_keeps_safety_envelope_for_500_evses() -> None:
    result = run_scale_case(500, cycles=15, mode=AllocationMode.SOC_PRIORITY, seed=7)
    assert result.evse_count == 500 and result.cycles == 15
    assert result.over_limit_violations == 0
    assert result.bounds_violations == 0
    assert result.max_phase_total_a <= 99.0 + 0.05
    assert result.total_allocations == 500 * 15
    assert result.paused_allocations > 0
    assert result.fault_events > 0 and result.derating_events > 0
    assert result.p95_latency_ms < 2000.0


def test_committed_scale_report_has_zero_safety_violations() -> None:
    report = (ROOT / "docs" / "SCALE_REPORT.md").read_text(encoding="utf-8")
    assert f"**v{APP_VERSION}**" in report
    assert "Total over-limit phase violations: **0**" in report
    assert "Safety verdict: **PASS**" in report
    assert "| 1000 |" in report
    payload = json.loads((ROOT / "data" / "scale_benchmark.json").read_text(encoding="utf-8"))
    assert payload["results"]
    assert all(r["over_limit_violations"] == 0 and r["bounds_violations"] == 0 for r in payload["results"])
