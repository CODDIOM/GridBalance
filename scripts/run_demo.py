"""Single-command demo launcher for GridBalance-IoT.

Starts:
  1. Mosquitto v5 MQTT Broker (local binary or Docker fallback; picks a free port if 1883 is busy)
  2. FastAPI Control Core + Web Operator Console (http://127.0.0.1:8000, or the next free port)
  3. Virtual Edge Simulators (Feeder Meter + EVSE #1-#4)
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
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


def port_available(port: int, host: str = "127.0.0.1") -> bool:
    """Return True when a local TCP port can be bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def choose_port(preferred: int, span: int = 20) -> int:
    """Use the preferred port when free, otherwise the next free one in range."""
    for port in range(preferred, preferred + span + 1):
        if port_available(port):
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_api(base_url: str, proc: subprocess.Popen, timeout_s: float = 25.0) -> bool:
    """Wait until /api/health answers; stop early if the backend process exits."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1) as res:
                if res.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.3)
    return False


def wait_for_mqtt(base_url: str, timeout_s: float = 10.0) -> bool:
    """Wait until the control core reports a live MQTT connection."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1) as res:
                payload = json.loads(res.read().decode("utf-8"))
            if payload.get("mqtt_connected"):
                return True
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(0.3)
    return False


def _local_mosquitto_conf(target_dir: Path, mqtt_port: int, ws_port: int) -> Path:
    """Write a temp Mosquitto config that binds the free MQTT/WebSocket ports."""
    source = (ROOT / "infra" / "mosquitto" / "mosquitto.conf").read_text(encoding="utf-8")
    source = source.replace("listener 1883 127.0.0.1", f"listener {mqtt_port} 127.0.0.1")
    source = source.replace("listener 9001 127.0.0.1", f"listener {ws_port} 127.0.0.1")
    conf = target_dir / "mosquitto-demo.conf"
    conf.write_text(source, encoding="utf-8")
    return conf


def _raise_interrupt(signum: int, frame: object) -> None:
    """Treat SIGTERM like Ctrl+C so the cleanup block stops every child service."""
    raise KeyboardInterrupt


def main() -> None:
    load_dotenv(ROOT / ".env")
    signal.signal(signal.SIGTERM, _raise_interrupt)
    mosquitto_bin = find_mosquitto()
    docker_bin = shutil.which("docker")
    used_docker = False
    procs: list[tuple[str, subprocess.Popen]] = []
    tmp_dir: tempfile.TemporaryDirectory[str] | None = None
    interrupted = False
    exit_code = 0

    try:
        mqtt_port = choose_port(1883)
        api_port = choose_port(8000)
        ws_port = choose_port(9001)
        while ws_port in (mqtt_port, api_port):
            ws_port = choose_port(ws_port + 1)
        env = os.environ.copy()
        env["MQTT_HOST"] = env.get("MQTT_HOST", "127.0.0.1")
        env["MQTT_PORT"] = str(mqtt_port)
        if mqtt_port != 1883:
            print(f"[i] Port 1883 is busy — MQTT broker will use 127.0.0.1:{mqtt_port}.", flush=True)
        if api_port != 8000:
            print(f"[i] Port 8000 is busy — web console will use 127.0.0.1:{api_port}.", flush=True)

        if mosquitto_bin is not None:
            print(f"[1/3] Starting local Mosquitto v5 MQTT broker on port {mqtt_port}...", flush=True)
            tmp_dir = tempfile.TemporaryDirectory(prefix="gridbalance-mosquitto-")
            conf = _local_mosquitto_conf(Path(tmp_dir.name), mqtt_port, ws_port)
            broker = subprocess.Popen([mosquitto_bin, "-c", str(conf)], cwd=str(ROOT), env=env)
            procs.append(("Mosquitto broker", broker))
        elif docker_bin is not None:
            print("[1/3] Local Mosquitto not found — starting Docker Mosquitto v5 container...", flush=True)
            subprocess.run([docker_bin, "rm", "-f", "gridbalance-mosquitto"], capture_output=True)
            docker_conf = ROOT / "infra" / "mosquitto" / "mosquitto-docker.conf"
            acl_conf = ROOT / "infra" / "mosquitto" / "acl.conf"
            used_docker = True
            broker = subprocess.Popen(
                [
                    docker_bin,
                    "run",
                    "--rm",
                    "--name",
                    "gridbalance-mosquitto",
                    "-p",
                    f"{mqtt_port}:1883",
                    "-v",
                    f"{docker_conf}:/mosquitto/config/mosquitto.conf:ro",
                    "-v",
                    f"{acl_conf}:/mosquitto/config/acl.conf:ro",
                    "eclipse-mosquitto:2.0",
                ],
                cwd=str(ROOT),
            )
            procs.append(("Mosquitto Docker container", broker))
        else:
            raise FileNotFoundError("Neither mosquitto nor docker is installed.")

        time.sleep(1.5)

        base_url = f"http://127.0.0.1:{api_port}"
        print(f"[2/3] Starting FastAPI Control Core & Web Console on {base_url} ...", flush=True)
        backend = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
            cwd=str(ROOT),
            env=env,
        )
        procs.append(("FastAPI control core", backend))
        if not wait_for_api(base_url, backend):
            detail = "the backend exited during startup" if backend.poll() is not None else "no HTTP answer within 25 s"
            raise RuntimeError(f"Control core failed to start on port {api_port}: {detail}.")
        if not wait_for_mqtt(base_url):
            print("[!] Warning: control core started but MQTT is not connected yet; check the broker log above.", flush=True)

        print("[3/3] Starting Virtual Edge Simulators (Feeder Meter + EVSE #1-#4)...", flush=True)
        simulators = subprocess.Popen([sys.executable, "-m", "simulators.runner"], cwd=str(ROOT), env=env)
        procs.append(("Virtual edge simulators", simulators))

        print(f"\n✅ GridBalance-IoT is running! Open {base_url} in your browser.", flush=True)
        print("Press Ctrl+C to stop all services.\n", flush=True)

        while all(p.poll() is None for _, p in procs):
            time.sleep(1.0)
        if not interrupted:
            stopped = [f"{name} (exit code {p.returncode})" for name, p in procs if p.poll() is not None]
            raise RuntimeError(f"Service stopped unexpectedly: {', '.join(stopped)}")

    except KeyboardInterrupt:
        interrupted = True
        print("\nShutting down GridBalance-IoT...")
    except (RuntimeError, FileNotFoundError) as exc:
        exit_code = 1
        print(f"\n❌ Demo failed: {exc}", file=sys.stderr)
    finally:
        for _, p in reversed(procs):
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for _, p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        if used_docker and docker_bin is not None:
            subprocess.run([docker_bin, "rm", "-f", "gridbalance-mosquitto"], capture_output=True)
        if tmp_dir is not None:
            tmp_dir.cleanup()
    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
