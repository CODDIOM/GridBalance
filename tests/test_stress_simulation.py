"""End-to-end KPI & stress-test verification over a real Mosquitto v5 MQTT broker."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from backend.agent_actions import apply_action
from backend.main import ControlCoreState
from backend.mqtt_worker import MQTTWorker
from shared.models import EVSEStatus
from simulators.evse_agent import VirtualEVSEAgent
from simulators.meter_agent import VirtualFeederMeter


def _find_mosquitto() -> str | None:
    for candidate in (
        shutil.which("mosquitto"),
        "/opt/homebrew/opt/mosquitto/sbin/mosquitto",
        "/usr/local/opt/mosquitto/sbin/mosquitto",
        "/usr/sbin/mosquitto",
    ):
        if candidate and Path(candidate).exists():
            return candidate
    return None


@pytest.mark.asyncio
async def test_e2e_kpi_targets_and_lwt_recovery(tmp_path: Path, monkeypatch):
    mosquitto_bin = _find_mosquitto()
    use_docker = mosquitto_bin is None and os.getenv("GRIDBALANCE_DOCKER_E2E") == "1" and shutil.which("docker") is not None
    if mosquitto_bin is None and not use_docker:
        pytest.skip("Mosquitto binary not available (set GRIDBALANCE_DOCKER_E2E=1 to run via Docker)")

    import socket

    test_port = 18883
    broker_proc = None
    already_running = False
    try:
        with socket.create_connection(("127.0.0.1", test_port), timeout=0.2):
            already_running = True
    except OSError:
        pass

    if not already_running:
        conf_file = Path(__file__).resolve().parent.parent / "infra" / "mosquitto" / "mosquitto-ci.conf"
        if mosquitto_bin is not None:
            broker_proc = subprocess.Popen(
                [mosquitto_bin, "-c", str(conf_file)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        else:
            docker_bin = shutil.which("docker")
            assert docker_bin is not None
            subprocess.run([docker_bin, "rm", "-f", "gridbalance-e2e-mosquitto"], capture_output=True)
            broker_proc = subprocess.Popen(
                [
                    docker_bin,
                    "run",
                    "--rm",
                    "--network",
                    "host",
                    "--name",
                    "gridbalance-e2e-mosquitto",
                    "-v",
                    f"{conf_file}:/mosquitto/config/mosquitto.conf:ro",
                    "eclipse-mosquitto:2.0",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )

    monkeypatch.setenv("MQTT_HOST", "127.0.0.1")
    monkeypatch.setenv("MQTT_PORT", str(test_port))

    state = ControlCoreState()
    state.db.close()
    from backend.database import TelemetryDatabase
    state.db = TelemetryDatabase(str(tmp_path / "test_gridbalance.db"))

    loop = asyncio.get_running_loop()
    state.mqtt = MQTTWorker(
        on_meter_telemetry=state.on_meter_telemetry,
        on_evse_telemetry=state.on_evse_telemetry,
        on_evse_status=state.on_evse_status,
        on_alert=state.on_alert,
    )

    broker_ready = already_running
    if not broker_ready and broker_proc is not None:
        for _ in range(50):
            if broker_proc.poll() is not None:
                err = broker_proc.stderr.read().decode("utf-8", errors="ignore") if broker_proc.stderr else ""
                pytest.fail(f"Mosquitto exited early (code {broker_proc.returncode}): {err}")
            try:
                with socket.create_connection(("127.0.0.1", test_port), timeout=0.2):
                    broker_ready = True
                    break
            except OSError:
                await asyncio.sleep(0.1)

    assert broker_ready, "Mosquitto test broker did not open port 18883 in time"
    state.mqtt.start(loop)

    meter = VirtualFeederMeter(initial_base_load_a=45.0)
    evses = [
        VirtualEVSEAgent("evse-1", initial_connected=True, initial_soc_pct=30.0),
        VirtualEVSEAgent("evse-2", initial_connected=True, initial_soc_pct=45.0),
        VirtualEVSEAgent("evse-3", initial_connected=True, initial_soc_pct=60.0),
        VirtualEVSEAgent("evse-4", initial_connected=False, initial_soc_pct=50.0),
    ]

    sim_tasks = [asyncio.create_task(meter.run())] + [asyncio.create_task(e.run()) for e in evses]

    try:
        # Wait for MQTT connection & initial telemetry
        for _ in range(25):
            if state.mqtt.connected and state.evses["evse-1"].connected_vehicle:
                break
            await asyncio.sleep(0.2)

        assert state.mqtt.connected, "Backend failed to connect to Mosquitto test broker"

        # 1. Daytime Peak (45 A + 3 EVs -> managed <= 99 A, unmanaged = 141 A)
        snap = state.run_control_cycle()
        await asyncio.sleep(2.2)
        snap = state.run_control_cycle()
        assert snap.managed_total_a <= 99.0
        assert snap.unmanaged_total_a == 141.0

        # 2. HVAC Surge (60 A + 3 EVs -> managed <= 99 A, unmanaged = 156 A)
        state._send_sim_action({"type": "set_base_load", "base_load_a": 60.0})
        await asyncio.sleep(4.5)
        snap = state.run_control_cycle()
        assert snap.base_load_a == 60.0
        assert snap.managed_total_a <= 99.0
        assert snap.unmanaged_total_a == 156.0

        # 3. Off-Peak Night Utilization (> 90% target)
        state._send_sim_action({"type": "set_base_load", "base_load_a": 20.0})
        state._send_sim_action({"type": "unplug", "evse_id": "evse-3"})
        await asyncio.sleep(2.5)
        snap = state.run_control_cycle()
        assert snap.kpis.night_utilization_pct >= 90.0

        # 4. LWT Offline Recovery (< 6.0 s target)
        state.on_evse_status("evse-2", {"evse_id": "evse-2", "status": "offline"})
        assert state.evses["evse-2"].status == EVSEStatus.OFFLINE
        assert state.kpis.last_offline_recovery_s is not None
        assert state.kpis.last_offline_recovery_s < 6.0

        # 5. A latched fault stays OFFLINE across telemetry ticks and a Reset heals it
        state._send_sim_action({"type": "fault", "evse_id": "evse-1"})
        for _ in range(4):
            await asyncio.sleep(0.75)
            state.run_control_cycle()
        assert state.evses["evse-1"].status == EVSEStatus.OFFLINE
        assert state.evses["evse-1"].current_a == 0.0

        ok, _, _ = apply_action(state, {"kind": "reset_evse", "params": {"evse_id": "evse-1"}})
        assert ok
        for _ in range(5):
            await asyncio.sleep(0.75)
            state.run_control_cycle()
        assert state.evses["evse-1"].status == EVSEStatus.CHARGING
        assert state.evses["evse-1"].current_a > 0.0

        # Final KPI Assertions
        assert snap.kpis.exceedance_pct == 0.0
        assert snap.kpis.last_throttle_latency_ms < 2000.0
    finally:
        for t in sim_tasks:
            t.cancel()
        state.mqtt.stop()
        state.db.close()
        if broker_proc is not None:
            broker_proc.terminate()
            broker_proc.wait(timeout=5)
        if use_docker:
            docker_bin = shutil.which("docker")
            if docker_bin:
                subprocess.run([docker_bin, "rm", "-f", "gridbalance-e2e-mosquitto"], capture_output=True)
