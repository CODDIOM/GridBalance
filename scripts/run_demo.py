"""Single-command demo launcher for GridBalance-IoT.

Starts:
  1. Mosquitto v5 MQTT Broker (127.0.0.1:1883)
  2. FastAPI Control Core + Web Operator Console (http://127.0.0.1:8000)
  3. Virtual Edge Simulators (Feeder Meter + EVSE #1-#4)
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_mosquitto() -> str:
    candidates = [
        shutil.which("mosquitto"),
        "/opt/homebrew/opt/mosquitto/sbin/mosquitto",
        "/usr/local/opt/mosquitto/sbin/mosquitto",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    raise FileNotFoundError("Mosquitto binary not found. Install with: brew install mosquitto")


def main() -> None:
    mosquitto_bin = find_mosquitto()
    mosquitto_conf = ROOT / "infra" / "mosquitto" / "mosquitto.conf"

    procs: list[subprocess.Popen] = []
    try:
        print("[1/3] Starting Mosquitto v5 MQTT broker...")
        procs.append(
            subprocess.Popen(
                [mosquitto_bin, "-c", str(mosquitto_conf)],
                cwd=str(ROOT),
            )
        )
        time.sleep(1.0)

        print("[2/3] Starting FastAPI Control Core & Web Console on http://127.0.0.1:8000 ...")
        procs.append(
            subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000"],
                cwd=str(ROOT),
            )
        )
        time.sleep(1.5)

        print("[3/3] Starting Virtual Edge Simulators (Feeder Meter + EVSE #1-#4)...")
        procs.append(
            subprocess.Popen(
                [sys.executable, "-m", "simulators.runner"],
                cwd=str(ROOT),
            )
        )

        print("\n✅ GridBalance-IoT is running! Open http://127.0.0.1:8000 in your browser.")
        print("Press Ctrl+C to stop all services.\n")

        while all(p.poll() is None for p in procs):
            time.sleep(1.0)

    except KeyboardInterrupt:
        print("\nShutting down GridBalance-IoT...")
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    main()
