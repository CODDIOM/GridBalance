"""Launcher guards: the demo must skip busy ports and fail fast on a dead backend."""

from __future__ import annotations

import socket
import subprocess
import sys

from scripts import run_demo


def test_choose_port_skips_busy_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        busy_port = int(busy.getsockname()[1])
        picked = run_demo.choose_port(busy_port)
        assert picked != busy_port
        assert run_demo.port_available(picked)


def test_wait_for_api_fails_fast_when_backend_exits() -> None:
    proc = subprocess.Popen([sys.executable, "-c", "raise SystemExit(2)"])
    proc.wait(timeout=5)
    assert run_demo.wait_for_api("http://127.0.0.1:9", proc, timeout_s=2.0) is False
