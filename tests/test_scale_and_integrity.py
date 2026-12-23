"""Scale benchmark (100 EVSEs), SHA-256 audit hash-chain integrity, and IEC PWM tests."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Literal

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.database import TelemetryDatabase
from backend.load_balancer import LoadBalancer, evse_phases
from backend.main import app
from edge_hw.esp32_mqtt_node import amps_to_pwm_duty, build_telemetry_payload
from shared.config import GridConfig
from shared.models import AlertEvent, AllocationMode, EVSEStatus, EVSETelemetry

PHASES: tuple[Literal["L1", "L2", "L3"], ...] = ("L1", "L2", "L3")


def test_100_evse_scale_and_latency_sla():
    cfg = GridConfig(feeder_limit_a=100.0, safety_margin_a=1.0, evse_count=100)
    lb = LoadBalancer(cfg)
    evses = [
        EVSETelemetry(
            evse_id=f"evse-{i}",
            status=EVSEStatus.CHARGING,
            current_a=16.0,
            power_kw=3.7 if i % 2 else 11.0,
            soc_pct=float(15 + (i * 7) % 80),
            priority=1 + (i % 5),
            phases=1 if i % 2 else 3,
            assigned_phase=PHASES[i % 3],
            allocated_limit_a=16.0,
            connected_vehicle=True,
        )
        for i in range(1, 101)
    ]

    t0 = time.perf_counter()
    for _ in range(50):
        res = lb.compute_allocations(base_load_a=35.0, evses=evses, mode=AllocationMode.SOC_PRIORITY)
    avg_ms = ((time.perf_counter() - t0) / 50.0) * 1000.0

    # Safety: base + EV current per phase must never exceed 99 A
    for ph in ("L1", "L2", "L3"):
        phase_ev = sum(
            res.allocations[e.evse_id] for e in evses if ph in evse_phases(e)
        )
        assert round(35.0 + phase_ev, 4) <= 99.0

    # IEC 61851-1 compliance: 0 A or [6 A, 32 A]
    for alloc in res.allocations.values():
        assert alloc == 0.0 or 6.0 <= alloc <= 32.0

    assert avg_ms < 50.0


def test_audit_hash_chain_and_tamper_detection():
    db = TelemetryDatabase(":memory:")
    db.log_alert(AlertEvent(id="a1", severity="info", source="tariff", message="Spot=2.50", operator="alice"))
    db.log_alert(AlertEvent(id="a2", severity="warning", source="thermal-guard", message="Temp=70C", operator="bob"))

    ok = db.verify_audit_chain()
    assert ok["valid"] is True
    assert ok["entries_checked"] == 2
    assert ok["broken_index"] is None

    # Simulate database tampering on row 2 message
    db._conn.execute("UPDATE audit_alerts SET message = 'Temp=40C' WHERE id = 'a2'")
    bad = db.verify_audit_chain()
    assert bad["valid"] is False
    assert bad["broken_index"] == 1
    assert bad["broken_id"] == "a2"
    db.close()


def test_audit_chain_stays_linear_across_two_connections(tmp_path: Path):
    db_path = str(tmp_path / "shared-audit.db")
    db_a = TelemetryDatabase(db_path)
    db_b = TelemetryDatabase(db_path)
    try:
        for i in range(6):
            db = db_a if i % 2 == 0 else db_b
            db.log_alert(AlertEvent(id=f"c{i}", severity="info", source="test", message=f"msg-{i}"))
        result = db_a.verify_audit_chain()
        assert result["valid"] is True
        assert result["entries_checked"] == 6
        seqs = [r[0] for r in db_a._conn.execute("SELECT chain_seq FROM audit_alerts ORDER BY chain_seq")]
        assert seqs == [1, 2, 3, 4, 5, 6]
    finally:
        db_a.close()
        db_b.close()


def test_operator_attribution_and_audit_verify_endpoint(monkeypatch):
    monkeypatch.setenv("GRIDBALANCE_API_KEY", "test-secret")
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        res = client.post(
            "/api/tariff/spot",
            json={"spot_price_tl": 4.25},
            headers={"X-API-Key": "test-secret", "X-Operator": "berat.celik"},
        )
        assert res.status_code == 200
        assert app.state.core.alerts[0].operator == "berat.celik"

        verify = client.get("/api/audit/verify").json()
        assert verify["valid"] is True
        assert verify["entries_checked"] >= 1
    finally:
        app.state.core = prev_core


def test_iec_pwm_duty_mapping_and_esp32_firmware():
    assert amps_to_pwm_duty(0.0) == 100.0
    assert amps_to_pwm_duty(5.5) == 100.0
    assert amps_to_pwm_duty(6.0) == 10.0
    assert amps_to_pwm_duty(16.0) == 26.7
    assert amps_to_pwm_duty(32.0) == 53.3

    payload = build_telemetry_payload("evse-1", 16.0, 50.0, 16.0)
    assert payload["pwm_duty_pct"] == 26.7

    ino = Path("edge_hw/esp32_cp_pwm.ino").read_text(encoding="utf-8")
    assert "ledcAttach" in ino
    assert "ampsToDutyPct" in ino
