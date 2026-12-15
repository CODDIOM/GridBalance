"""Live check for the optional AI Ops Agent narration endpoint.

The agent works fully offline. When ``GRIDBALANCE_LLM_BASE_URL`` points at an OpenAI-compatible
``/chat/completions`` endpoint (and ``GRIDBALANCE_LLM_API_KEY`` holds the key), this script makes a
real call and checks that:

* the worker collects a sentence without blocking the caller,
* every number in that sentence exists in the telemetry payload (the number guard),
* a fabricated sentence is rejected by the same guard,
* the copilot rewriter keeps the deterministic numbers.

Anonymous endpoints usually allow one reply every 45 s per IP address, so the script retries.

Usage::

    set -a; source .env; set +a
    uv run python scripts/verify_llm_narration.py

Exit codes: ``0`` verified, ``1`` endpoint answered but the guard rejected the text,
``2`` endpoint is not configured or unreachable.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.agent_narration import NarrationWorker, numbers_supported, polish_answer  # noqa: E402
from backend.ai_agent import NARRATION_PROMPT  # noqa: E402
from backend.control_core import ControlCoreState  # noqa: E402
from shared.config import load_dotenv  # noqa: E402
from shared.models import EVSEStatus  # noqa: E402

WAIT_TICKS = 100
ATTEMPTS = 4
RATE_LIMIT_WAIT_S = 46.0


def _payload(agent: object) -> dict[str, object]:
    insights = getattr(agent, "insights", [])[:3]
    return {
        "telemetry": {
            "base_load_a": 74.0,
            "headroom_a": 18.5,
            "temp_c": 46.7,
            "voltage_v": 397.2,
            "tariff_tier": "peak",
        },
        "insights": [
            {"id": i["id"], "title": i["title"], "severity": i["severity"], "confidence": i["confidence"]}
            for i in insights
        ],
    }


def _live_core() -> ControlCoreState:
    core = ControlCoreState(db_path=":memory:")
    core.base_load_a = 74.0
    for i in range(1, 5):
        evse = core.evses[f"evse-{i}"]
        evse.connected_vehicle = True
        evse.status = EVSEStatus.CHARGING
        evse.soc_pct = 30.0 + i * 12.0
    core.run_control_cycle()
    core.ai_agent.assess(core)
    return core


def _collect(worker: NarrationWorker, payload: dict[str, object]) -> str | None:
    """Drive the worker until it settles, then return the accepted sentence."""
    text = None
    settled = False
    for _ in range(WAIT_TICKS):
        text = worker.sentence(payload)
        settled = settled or worker.status != "running"
        if settled:
            break
        time.sleep(0.1)
    return text


def _wait_window(attempt: int) -> None:
    if attempt > 1:
        print(f"          the endpoint is rate limited — waiting {RATE_LIMIT_WAIT_S:.0f} s")
        time.sleep(RATE_LIMIT_WAIT_S)


def _verify_narration(worker: NarrationWorker, payload: dict[str, object]) -> str | None:
    for attempt in range(1, ATTEMPTS + 1):
        _wait_window(attempt)
        started = time.monotonic()
        text = _collect(worker, payload)
        elapsed_ms = round((time.monotonic() - started) * 1000.0, 1)
        print(
            f"status   : {worker.status} on attempt {attempt} "
            f"(caller returned in {elapsed_ms} ms, worker latency {worker.latency_ms} ms)"
        )
        if text or worker.status in ("rejected", "disabled"):
            return text
    return None


def _verify_polish() -> None:
    answer = "Feeder is drawing 74.0 A of a 95.0 A envelope with 18.5 A headroom (tariff peak)."
    question = "How much headroom do we have right now?"
    for attempt in range(1, ATTEMPTS + 1):
        _wait_window(attempt)
        polished = polish_answer(question, answer)
        if polished:
            print(f"polished : {polished}")
            kept = numbers_supported(polished, answer, include_strings=True)
            print(f"polish # : {'kept the numbers' if kept else 'MISMATCH'}")
            return
    print("polished : unavailable (copilot keeps the deterministic answer)")


def main() -> int:
    load_dotenv(ROOT / ".env")
    base_url = os.getenv("GRIDBALANCE_LLM_BASE_URL", "").strip()
    if not base_url:
        print("GRIDBALANCE_LLM_BASE_URL is not set — the agent stays on deterministic templates.")
        return 2
    print(f"endpoint : {base_url}")
    print(f"model    : {os.getenv('GRIDBALANCE_LLM_MODEL', 'gpt-4o-mini')}")

    core = _live_core()
    payload = _payload(core.ai_agent)
    worker = NarrationWorker(NARRATION_PROMPT)
    text = _verify_narration(worker, payload)

    if not text:
        if worker.status == "rejected":
            print("The endpoint answered, but the number guard rejected the sentence.")
            return 1
        print("No sentence was collected — check the key, model id and network path.")
        return 2
    print(f"narration: {text}")

    guard_ok = numbers_supported(text, payload)
    print(f"numbers  : {'all supported by telemetry' if guard_ok else 'MISMATCH — rejected'}")
    poisoned = "Feeder is drawing 1234.5 A at 999 V."
    print(f"guard    : {'rejects fabricated numbers' if not numbers_supported(poisoned, payload) else 'FAILED'}")

    _verify_polish()

    core.db.close()
    return 0 if guard_ok and worker.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
