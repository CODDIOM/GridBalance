"""Capture the four operator-console views for the submission deck.

The deck filled its "VIEW 1..4" slides from screenshots taken by hand. This script takes them
again from the running app, so the slides always show the current interface.

The page is opened with ``?demo=1``, so the browser-side simulator feeds the same numbers the public
GitHub Pages demo shows; the machine has no MQTT broker, and empty chargers would misrepresent
the interface.

Usage::

    uv run python scripts/capture_ui_evidence.py

Output: ``deliverables/evidence/ui_overview.png``, ``ui_chargers.png``, ``ui_audit.png`` and
``ui_ai_planner.png`` at 1600x1000.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

OUT_DIR = ROOT / "deliverables" / "evidence"
VIEWS = (
    ("ui_overview", "Overview", None),
    ("ui_chargers", "Chargers & Control", "nav_chargers"),
    ("ui_audit", "Audit & Sessions", "nav_audit"),
    ("ui_ai_planner", "AI Planner", "#nav-ai-tab"),
)
VIEWPORT = {"width": 1600, "height": 1000}


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_app(base_url: str, attempts: int = 90) -> bool:
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1):
                return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    return False


def capture() -> list[Path]:
    from playwright.sync_api import sync_playwright

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    written: list[Path] = []
    try:
        if not _wait_for_app(base_url):
            raise RuntimeError("the app did not answer /api/health")
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": VIEWPORT["width"], "height": VIEWPORT["height"]})
            page.goto(f"{base_url}/?demo=1", wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(6000)
            for filename, label, tab in VIEWS:
                if tab:
                    target = tab if tab.startswith("#") else f"button[data-i18n='{tab}']"
                    page.locator(target).click()
                page.wait_for_timeout(1800)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(300)
                out = OUT_DIR / f"{filename}.png"
                page.screenshot(path=str(out))
                written.append(out)
                print(f"{label:<20} -> {out.relative_to(ROOT)}")

            # The agent card is a conversation, so it needs one question in the transcript. The
            # HVAC-surge scenario creates an actionable insight, which also shows the Apply button.
            page.locator("button[data-i18n='nav_chargers']").click()
            page.wait_for_timeout(800)
            page.locator("button[onclick=\"triggerScenario('hvac_surge')\"]").click()
            page.wait_for_timeout(3000)
            page.locator("#agent-copilot-input").fill("Why is this recommended?")
            page.locator("#agent-copilot-form button[type='submit']").click()
            page.wait_for_selector("#agent-copilot-answer .agent-answer-text", timeout=8000)
            page.wait_for_timeout(600)
            chat_out = OUT_DIR / "ui_agent_chat.png"
            page.locator("#ai-agent-card").screenshot(path=str(chat_out))
            written.append(chat_out)
            print(f"{'AI Ops Agent chat':<20} -> {chat_out.relative_to(ROOT)}")
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:  # pragma: no cover - shutdown guard
            server.kill()
    return written


if __name__ == "__main__":
    capture()
