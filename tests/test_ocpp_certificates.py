"""Tests for OCPP 2.0.1 certificate lifecycle actions, validation and device-model exposure."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import backend.ocpp_certificates as certificates_module
from backend.control_core import ControlCoreState
from backend.main import app
from backend.ocpp_certificates import (
    MAX_CERTIFICATE_BYTES,
    CertificateStore,
    canonical_certificate,
    certificate_hash,
    get_certificate_store,
    parse_certificate,
)
from backend.ocpp_security import issue_certificate, verify_certificate
from backend.ocpp_ws import process_ocpp_frame

NOW = 1_800_000_000.0


def _raw(cert: dict[str, Any]) -> str:
    return json.dumps(cert, sort_keys=True, separators=(",", ":"))


def _cert(
    csr: str = "csr-material-1234",
    cert_type: str = "ChargingStationCertificate",
    evse_id: str = "evse-1",
    ttl_s: int = 86400,
) -> dict[str, Any]:
    return issue_certificate(evse_id, csr, cert_type, ttl_s=ttl_s, now=NOW)


def _ws(core: ControlCoreState, evse_id: str, uid: str, action: str, payload: Any) -> list[Any]:
    raw = process_ocpp_frame(evse_id, json.dumps([2, uid, action, payload]), core)
    assert raw is not None
    reply: list[Any] = json.loads(raw)
    return reply


def test_certificate_install_validation_and_capacity(monkeypatch: pytest.MonkeyPatch) -> None:
    store = CertificateStore()
    cert = _cert()
    payload = {"certificate": _raw(cert), "certificateType": "ChargingStationCertificate"}
    status, reason, record = store.install("evse-1", payload, now_ts=NOW)
    assert status == "Accepted" and reason == "" and record is not None
    assert record["serial"] == cert["serial"] and record["certificateType"] == "ChargingStationCertificate"
    digest = certificate_hash(cert)
    assert record["hash"] == digest["hash"] and len(record["hash"]) == 64
    assert digest["hashAlgorithm"] == "SHA256"
    assert digest["hash"] == hashlib.sha256(canonical_certificate(cert).encode("utf-8")).hexdigest()

    # Re-installing the same certificate is idempotent and does not double-store it.
    same_status, _, same_record = store.install("evse-1", payload, now_ts=NOW + 30)
    assert same_status == "Accepted" and same_record is not None and same_record["hash"] == record["hash"]
    assert same_record["installedAt"] != record["installedAt"]
    assert store.summary("evse-1", now_ts=NOW)["installed"] == 1

    tampered = dict(cert)
    tampered["signature"] = "0" * 64
    expired = issue_certificate("evse-1", "expired-csr", "ChargingStationCertificate", ttl_s=1, now=NOW - 100)
    weird_type = _cert("weird-csr", cert_type="WeirdCertificate")
    bad_payloads: list[tuple[Any, str]] = [
        ("not-an-object", "Failed"),
        ({}, "Rejected"),
        ({"certificate": ""}, "Rejected"),
        ({"certificate": "not-json"}, "Rejected"),
        ({"certificate": json.dumps(["a", "list"])}, "Rejected"),
        ({"certificate": "x" * (MAX_CERTIFICATE_BYTES + 1)}, "Rejected"),
        ({"certificate": '{"a":"bad\x01char"}'}, "Rejected"),
        ({"certificate": _raw(tampered)}, "Rejected"),
        ({"certificate": _raw(expired)}, "Rejected"),
        ({"certificate": _raw(weird_type)}, "Rejected"),
        ({"certificate": _raw(cert), "certificateType": "MORootCertificate"}, "Rejected"),
        ({"certificate": _raw(cert), "certificateType": "BogusType"}, "Rejected"),
    ]
    for bad, expected in bad_payloads:
        status, reason, rec = store.install("evse-1", bad, now_ts=NOW)
        assert status == expected and reason and rec is None, bad
    assert parse_certificate(None)[0] is None and parse_certificate(5)[0] is None
    assert store.summary("evse-1", now_ts=NOW)["installed"] == 1

    second = _cert("csr-second")
    assert store.install("evse-1", {"certificate": _raw(second)}, now_ts=NOW)[0] == "Accepted"
    assert store.install("evse-1", {"certificate": _raw(second), "certificateType": second["certificateType"]}, now_ts=NOW)[0] == "Accepted"
    assert store.summary("evse-1", now_ts=NOW)["installed"] == 2

    monkeypatch.setattr(certificates_module, "MAX_CERTIFICATES", 2)
    third = _cert("csr-third")
    status, reason, rec = store.install("evse-1", {"certificate": _raw(third)}, now_ts=NOW)
    assert status == "Rejected" and "limit" in reason and rec is None
    assert store.install("evse-1", payload, now_ts=NOW)[0] == "Accepted"


def test_install_chain_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    store = CertificateStore()
    root = _cert("root-csr", "CSMSRootCertificate")
    leaf = _cert("leaf-csr", "ChargingStationCertificate")
    chain_payload = {
        "certificateChain": json.dumps([root, leaf]),
        "certificateType": "ChargingStationCertificate",
    }
    status, reason, record = store.install_chain("evse-1", chain_payload, now_ts=NOW)
    assert status == "Accepted" and reason == "" and record is not None
    assert record["serial"] == leaf["serial"]
    summary = store.summary("evse-1", now_ts=NOW)
    assert summary["installed"] == 2
    assert {c["certificateType"] for c in summary["certificates"]} == {
        "CSMSRootCertificate",
        "ChargingStationCertificate",
    }

    # A single certificate object (not a list) is accepted too.
    single = _cert("single-csr", "V2GChargingStationCertificate")
    ok, _, single_rec = store.install_chain("evse-1", {"certificateChain": _raw(single)}, now_ts=NOW)
    assert ok == "Accepted" and single_rec is not None and single_rec["serial"] == single["serial"]

    tampered_leaf = dict(leaf)
    tampered_leaf["signature"] = "f" * 64
    bad_chains: list[Any] = [
        "not-a-dict",
        {},
        {"certificateChain": ""},
        {"certificateChain": "not-json"},
        {"certificateChain": "[]"},
        {"certificateChain": json.dumps([root, leaf, single, _cert("extra-csr")])},
        {"certificateChain": json.dumps([root, "not-an-object"])},
        {"certificateChain": json.dumps([root, tampered_leaf])},
        {"certificateChain": _raw(root), "certificateType": "ChargingStationCertificate"},
    ]
    for bad in bad_chains:
        status, reason, rec = store.install_chain("evse-2", bad, now_ts=NOW)
        assert status == "Rejected" and reason and rec is None, bad
    assert store.summary("evse-2", now_ts=NOW)["installed"] == 0

    # A chain that would overflow capacity is rejected atomically.
    monkeypatch.setattr(certificates_module, "MAX_CERTIFICATES", 2)
    fresh = CertificateStore()
    assert fresh.install("evse-1", {"certificate": _raw(_cert("first-csr"))}, now_ts=NOW)[0] == "Accepted"
    status, reason, rec = fresh.install_chain("evse-1", chain_payload, now_ts=NOW)
    assert status == "Rejected" and "limit" in reason and rec is None
    assert fresh.summary("evse-1", now_ts=NOW)["installed"] == 1


def test_delete_list_and_summary() -> None:
    store = CertificateStore()
    station = _cert("station-csr", "ChargingStationCertificate")
    root = _cert("root-csr", "CSMSRootCertificate")
    assert store.install("evse-1", {"certificate": _raw(station)}, now_ts=NOW)[0] == "Accepted"
    assert store.install("evse-1", {"certificate": _raw(root)}, now_ts=NOW)[0] == "Accepted"

    status, reason, hashes = store.list_installed("evse-1", now_ts=NOW)
    assert status == "Accepted" and reason == "" and len(hashes) == 2
    assert all(item["hashAlgorithm"] == "SHA256" and len(item["hash"]) == 64 for item in hashes)

    status, _, filtered = store.list_installed("evse-1", {"certificateType": ["CSMSRootCertificate"]}, now_ts=NOW)
    assert status == "Accepted" and [item["hash"] for item in filtered] == [certificate_hash(root)["hash"]]
    status, _, string_filtered = store.list_installed(
        "evse-1", {"certificateType": "ChargingStationCertificate"}, now_ts=NOW
    )
    assert status == "Accepted" and [item["hash"] for item in string_filtered] == [certificate_hash(station)["hash"]]
    bad_filters: list[Any] = [
        "not-a-dict",
        {"certificateType": []},
        {"certificateType": "BogusType"},
        {"certificateType": [1]},
        {"certificateType": ["ChargingStationCertificate", "BogusType"]},
    ]
    for bad_filter in bad_filters:
        status, reason, items = store.list_installed("evse-1", bad_filter, now_ts=NOW)
        assert status == "Invalid" and reason and items == [], bad_filter
    assert store.list_installed("evse-2", now_ts=NOW) == ("NotFound", "", [])
    assert store.list_installed("evse-1", {"certificateType": "MORootCertificate"}, now_ts=NOW)[0] == "NotFound"

    station_hash = certificate_hash(station)["hash"]
    root_hash = certificate_hash(root)["hash"]
    for bad_del, expected in (
        ("not-a-dict", "Failed"),
        ({}, "Failed"),
        ({"certificateHashData": "x"}, "Failed"),
        ({"certificateHashData": {"hashAlgorithm": "MD5", "hash": station_hash}}, "Failed"),
        ({"certificateHashData": {"hashAlgorithm": "SHA256", "hash": "xyz"}}, "Failed"),
        ({"certificateHashData": {"hashAlgorithm": "SHA256", "hash": "0" * 64}}, "NotFound"),
    ):
        status, reason, removed = store.delete("evse-1", bad_del, now_ts=NOW)
        assert status == expected and reason and removed is None, bad_del

    status, reason, removed = store.delete(
        "evse-1", {"certificateHashData": {"hashAlgorithm": "SHA256", "hash": station_hash.upper()}}, now_ts=NOW
    )
    assert status == "Accepted" and reason == "" and removed is not None and removed["serial"] == station["serial"]
    assert store.delete(
        "evse-1", {"certificateHashData": {"hashAlgorithm": "SHA256", "hash": station_hash}}, now_ts=NOW
    )[0] == "NotFound"
    status, reason, removed = store.delete(
        "evse-1", {"certificateHashData": {"hashAlgorithm": "SHA256", "hash": root_hash}}, now_ts=NOW
    )
    assert status == "Accepted" and removed is not None and removed["serial"] == root["serial"]
    assert store.list_installed("evse-1", now_ts=NOW) == ("NotFound", "", [])

    short_lived = _cert("short-csr", ttl_s=10)
    assert store.install("evse-1", {"certificate": _raw(short_lived)}, now_ts=NOW)[0] == "Accepted"
    live_summary = store.summary("evse-1", now_ts=NOW)
    expired_summary = store.summary("evse-1", now_ts=NOW + 60)
    assert live_summary["installed"] == 1 and live_summary["certificates"][0]["expired"] is False
    assert expired_summary["certificates"][0]["expired"] is True
    for field in ("hash", "serial", "subject", "issuer", "certificateType", "notBefore", "notAfter", "installedAt"):
        assert field in live_summary["certificates"][0]
    assert store.summary("evse-2", now_ts=NOW) == {"installed": 0, "certificates": []}


def test_ws_certificate_lifecycle_and_device_model() -> None:
    core = ControlCoreState(db_path=":memory:")
    signed = _ws(
        core,
        "evse-1",
        "cert-1",
        "SignCertificate",
        {"csr": "dGVzdC1jc3ItbWF0ZXJpYWw=", "certificateType": "ChargingStationCertificate"},
    )
    assert signed[2]["status"] == "Accepted"
    cert_json = signed[2]["certificate"]
    cert = json.loads(cert_json)
    assert verify_certificate(cert)

    installed = _ws(
        core,
        "evse-1",
        "cert-2",
        "InstallCertificate",
        {"certificate": cert_json, "certificateType": "ChargingStationCertificate"},
    )
    assert installed == [3, "cert-2", {"status": "Accepted"}]
    assert any(
        f"InstallCertificate accepted (serial {cert['serial']}, type ChargingStationCertificate)." in a.message
        for a in core.alerts
    )
    assert any(
        entry["action"] == "InstallCertificate" and entry["payload"]["status"] == "Accepted"
        for entry in core.ocpp_log
    )
    duplicate = _ws(core, "evse-1", "cert-3", "InstallCertificate", {"certificate": cert_json})
    assert duplicate[2] == {"status": "Accepted"}
    rejected = _ws(core, "evse-1", "cert-4", "InstallCertificate", {"certificate": "not-json"})
    assert rejected[2] == {"status": "Rejected"}
    assert any("InstallCertificate rejected (certificate is not valid JSON)." in a.message for a in core.alerts)
    failed = _ws(core, "evse-1", "cert-5", "InstallCertificate", {})
    assert failed[2] == {"status": "Rejected"}
    assert any("InstallCertificate rejected (certificate is required)." in a.message for a in core.alerts)

    listed = _ws(core, "evse-1", "cert-6", "GetInstalledCertificateIds", {})
    assert listed[0] == 3 and listed[2]["status"] == "Accepted"
    hashes = listed[2]["certificateHashData"]
    assert len(hashes) == 1 and hashes[0]["hash"] == certificate_hash(cert)["hash"]
    filtered = _ws(
        core, "evse-1", "cert-7", "GetInstalledCertificateIds", {"certificateType": ["CSMSRootCertificate"]}
    )
    assert filtered[2] == {"status": "NotFound", "certificateHashData": []}
    invalid = _ws(
        core, "evse-1", "cert-8", "GetInstalledCertificateIds", {"certificateType": ["BogusType"]}
    )
    assert invalid[0] == 4 and invalid[2] == "FormationViolation"

    leaf = issue_certificate("evse-1", "leaf-csr-1234", "V2GChargingStationCertificate")
    chain = _ws(
        core,
        "evse-1",
        "cert-9",
        "CertificateSigned",
        {"certificateChain": _raw(leaf), "certificateType": "V2GChargingStationCertificate"},
    )
    assert chain == [3, "cert-9", {"status": "Accepted"}]
    assert any("CertificateSigned accepted (serial " in a.message for a in core.alerts)
    bad_chain = _ws(core, "evse-1", "cert-10", "CertificateSigned", {"certificateChain": "[]"})
    assert bad_chain[2] == {"status": "Rejected"}
    assert any("CertificateSigned rejected (" in a.message for a in core.alerts)

    prev_core = app.state.core
    app.state.core = core
    try:
        model = TestClient(app).get("/api/evse/evse-1/ocpp201").json()
    finally:
        app.state.core = prev_core
    certificates = model["certificates"]
    assert certificates["installed"] == 2
    assert certificates["certificates"][0]["hash"] == certificate_hash(cert)["hash"]
    assert certificates["certificates"][0]["certificateType"] == "ChargingStationCertificate"
    assert certificates["certificates"][0]["expired"] is False
    assert certificates["certificates"][1]["certificateType"] == "V2GChargingStationCertificate"

    # Existing GetCertificateStatus recognises installed certificates as Good.
    ocsp = _ws(core, "evse-1", "cert-11", "GetCertificateStatus", {"certificate": cert_json})
    assert ocsp[2]["status"] == "Accepted"
    decoded = json.loads(base64.b64decode(ocsp[2]["ocspResult"]).decode("utf-8"))
    assert decoded == {"certificateStatus": "Good"}

    deleted = _ws(
        core,
        "evse-1",
        "cert-12",
        "DeleteCertificate",
        {"certificateHashData": {"hashAlgorithm": "SHA256", "hash": certificate_hash(cert)["hash"]}},
    )
    assert deleted == [3, "cert-12", {"status": "Accepted"}]
    assert any(f"certificate deleted (serial {cert['serial']})." in a.message for a in core.alerts)
    missing = _ws(
        core,
        "evse-1",
        "cert-13",
        "DeleteCertificate",
        {"certificateHashData": {"hashAlgorithm": "SHA256", "hash": certificate_hash(cert)["hash"]}},
    )
    assert missing[2] == {"status": "NotFound"}
    assert any("DeleteCertificate rejected (unknown certificate hash)." in a.message for a in core.alerts)
    malformed = _ws(core, "evse-1", "cert-14", "DeleteCertificate", {})
    assert malformed[2] == {"status": "Failed"}
    assert get_certificate_store(core).summary("evse-1")["installed"] == 1


def test_certificate_store_isolation_per_core_and_evse() -> None:
    core_a = ControlCoreState(db_path=":memory:")
    core_b = ControlCoreState(db_path=":memory:")
    store_a = get_certificate_store(core_a)
    store_b = get_certificate_store(core_b)
    assert store_a is get_certificate_store(core_a)
    assert store_a is not store_b

    signed = _ws(core_a, "evse-1", "iso-1", "SignCertificate", {"csr": "dGVzdC1pc29sYXRpb24="})
    cert_json = signed[2]["certificate"]
    assert _ws(core_a, "evse-1", "iso-2", "InstallCertificate", {"certificate": cert_json})[2] == {
        "status": "Accepted"
    }
    assert store_a.summary("evse-1")["installed"] == 1
    assert store_a.summary("evse-2")["installed"] == 0
    assert store_b.summary("evse-1")["installed"] == 0
    assert _ws(core_b, "evse-1", "iso-3", "GetInstalledCertificateIds", {})[2] == {
        "status": "NotFound",
        "certificateHashData": [],
    }
