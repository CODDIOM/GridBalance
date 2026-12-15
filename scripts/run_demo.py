"""Single-command demo launcher for GridBalance-IoT.

Starts:
  1. Mosquitto v5 MQTT Broker (127.0.0.1:1883 — local binary or Docker fallback)
  2. FastAPI Control Core + Web Operator Console (http://127.0.0.1:8000)
  3. Virtual Edge Simulators (Feeder Meter + EVSE #1-#4)
"""

from __future__ import annotations

import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shared.config import load_dotenv  # noqa: E402


def find_mosquitto() -> str | None:
    candidates = [
        shutil.which("mosquitto"),
        "/opt/homebrew/opt/mosquitto/sbin/mosquitto",
        "/usr/local/opt/mosquitto/sbin/mosquitto",
        "/usr/sbin/mosquitto",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def main() -> None:
    load_dotenv(ROOT / ".env")
    mosquitto_bin = find_mosquitto()
    docker_bin = shutil.which("docker")
    used_docker = False

    procs: list[subprocess.Popen] = []
    try:
        if mosquitto_bin is not None:
            print("[1/3] Starting local Mosquitto v5 MQTT broker...")
            mosquitto_conf = ROOT / "infra" / "mosquitto" / "mosquitto.conf"
            procs.append(subprocess.Popen([mosquitto_bin, "-c", str(mosquitto_conf)], cwd=str(ROOT)))
        elif docker_bin is not None:
            print("[1/3] Local Mosquitto not found — starting Docker Mosquitto v5 container...")
            subprocess.run([docker_bin, "rm", "-f", "gridbalance-mosquitto"], capture_output=True)
            docker_conf = ROOT / "infra" / "mosquitto" / "mosquitto-docker.conf"
            acl_conf = ROOT / "infra" / "mosquitto" / "acl.conf"
            used_docker = True
            procs.append(
                subprocess.Popen(
                    [
                        docker_bin,
                        "run",
                        "--rm",
                        "--name",
                        "gridbalance-mosquitto",
                        "-p",
                        "1883:1883",
                        "-v",
                        f"{docker_conf}:/mosquitto/config/mosquitto.conf:ro",
                        "-v",
                        f"{acl_conf}:/mosquitto/config/acl.conf:ro",
                        "eclipse-mosquitto:2.0",
                    ],
                    cwd=str(ROOT),
                )
            )
        else:
            raise FileNotFoundError("Neither mosquitto nor docker is installed.")

        time.sleep(1.5)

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
        if used_docker and docker_bin is not None:
            subprocess.run([docker_bin, "rm", "-f", "gridbalance-mosquitto"], capture_output=True)


if __name__ == "__main__":
    main()
