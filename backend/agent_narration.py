"""Optional LLM narration for the AI Ops Agent, kept off the control loop.

Two rules make the language model safe to use here:

* **Never block.** The reasoning pass runs on the 2 s control loop, so model calls run in a single
  worker thread with a TTL cache; the deterministic template is always the fallback.
* **Never invent a number.** A rewrite is accepted only if every number in it already exists in
  the telemetry payload it was given. Otherwise the rewrite is dropped and counted as rejected.

Without ``GRIDBALANCE_LLM_BASE_URL`` everything degrades to the deterministic templates.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Optional
from urllib.parse import urlparse

NUMBER_TOKEN = re.compile(r"\d+(?:\.\d+)?")
DEFAULT_TTL_S = 30.0
DEFAULT_REQUEST_TIMEOUT_S = 2.5
RESUBMIT_COOLDOWN_S = 1.0


def request_timeout_s() -> float:
    """Per-call timeout, tunable for slow public or self-hosted endpoints."""
    raw = os.getenv("GRIDBALANCE_LLM_TIMEOUT_S", "").strip()
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_REQUEST_TIMEOUT_S
    return value if value > 0 else DEFAULT_REQUEST_TIMEOUT_S


def collect_numbers(value: Any, out: set[float], include_strings: bool = False) -> None:
    """Walk a nested payload and record every numeric value rounded to one decimal.

    Numbers that sit inside strings are read only for plain-text comparisons; scanning the
    identifiers of a telemetry payload would let an invented figure slip through.
    """
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        out.add(round(float(value), 1))
    elif isinstance(value, dict):
        for key, item in value.items():
            collect_numbers(item, out, include_strings or key in ("title", "rationale"))
    elif isinstance(value, (list, tuple)):
        for item in value:
            collect_numbers(item, out, include_strings)
    elif isinstance(value, str) and include_strings:
        for token in NUMBER_TOKEN.findall(value):
            out.add(round(float(token), 1))


def numbers_supported(sentence: str, payload: Any, include_strings: bool = False) -> bool:
    """True when every number in ``sentence`` already exists in ``payload``."""
    known: set[float] = set()
    collect_numbers(payload, known, include_strings)
    return all(round(float(token), 1) in known for token in NUMBER_TOKEN.findall(sentence))


def allowed_numbers(payload: Any) -> list[float]:
    """Every number the model is allowed to quote, so it does not invent one."""
    known: set[float] = set()
    collect_numbers(payload, known)
    return sorted(known)


def _prompt_content(payload: dict[str, Any]) -> str:
    """Payload plus the closed list of numbers the sentence may contain."""
    allowed = ", ".join(f"{value:g}" for value in allowed_numbers(payload))
    return f"{json.dumps(payload)}\n\nOnly these numbers may appear: {allowed or 'none'}."


def _chat(system_prompt: str, user_content: str, max_tokens: int, temperature: float) -> Optional[str]:
    """One OpenAI-compatible call. Returns ``None`` when unconfigured or unreachable."""
    base_url = os.getenv("GRIDBALANCE_LLM_BASE_URL")
    if not base_url:
        return None
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    payload = {
        "model": os.getenv("GRIDBALANCE_LLM_MODEL", "gpt-4o-mini"),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {"Content-Type": "application/json"}
    api_key = (os.getenv("GRIDBALANCE_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(  # noqa: S310 - scheme validated above
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:  # pragma: no cover - network path, exercised with a fake transport in tests
        with urllib.request.urlopen(request, timeout=request_timeout_s()) as response:  # noqa: S310 - scheme validated above
            body = json.loads(response.read().decode("utf-8"))
        answer = body["choices"][0]["message"].get("content")
        # Reasoning-only models leave ``content`` empty when the token budget runs out.
        return str(answer).strip() if answer else None
    except Exception:  # noqa: BLE001 - narration must never break the control loop
        return None


def polish_answer(question: str, answer: str) -> Optional[str]:
    """Rewrite a copilot answer in one clear sentence matching the question's language."""
    polished = _chat(
        "Rewrite the operator answer in one clear sentence in the same language as the question. Keep every number.",
        json.dumps({"question": question, "answer": answer}),
        max_tokens=120,
        temperature=0.1,
    )
    if polished and numbers_supported(polished, answer, include_strings=True):
        return polished
    return None


def grounded_qa(question: str, telemetry_summary: str, facts: dict[str, Any]) -> Optional[str]:
    """Answer an open-ended operator question grounded in live GridBalance telemetry & IEC specs."""
    specs = [6, 32, 99, 100, 160, 400, 50, 61851, 15118, 2, 1.6, 2.0]
    prompt = (
        "You are GridBalance-IoT AI Copilot (4-tier EV load balancer, IEC 61851-1 6-32 A, <= 99 A / 160 A feeder, "
        "MQTT v5 LWT, OCPP 1.6J/2.0.1, Auto-BESS/V2G). Answer concisely in 1-2 sentences in the question's language "
        "using only the provided telemetry and specs; never invent metrics."
    )
    reply = _chat(prompt, json.dumps({"question": question, "telemetry": telemetry_summary, "facts": facts}), max_tokens=140, temperature=0.2)
    guard_ctx = {"telemetry": telemetry_summary, "facts": facts, "specs": specs}
    if reply and numbers_supported(reply, guard_ctx, include_strings=True):
        return reply
    return None


class NarrationWorker:
    """TTL-cached, non-blocking narration for the agent's one-line situation summary."""

    def __init__(self, system_prompt: str, ttl_s: float = DEFAULT_TTL_S) -> None:
        self.system_prompt = system_prompt
        self.ttl_s = ttl_s
        self.text: Optional[str] = None
        self.status: str = "disabled"
        self.rejected: int = 0
        self.latency_ms: Optional[float] = None
        self._done_at: float = 0.0
        self._started_at: float = 0.0
        self._future: Optional[Future[Optional[str]]] = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai-agent-narration")

    def sentence(self, payload: dict[str, Any]) -> Optional[str]:
        """Return the cached sentence and refresh it in the background when stale."""
        if not os.getenv("GRIDBALANCE_LLM_BASE_URL"):
            self.status = "disabled"
            return None
        now = time.monotonic()
        if self._collect(now, payload):
            return self.text
        stale = self.text is None or (now - self._done_at) > self.ttl_s
        cooling = (now - self._started_at) > RESUBMIT_COOLDOWN_S
        if self._future is None and stale and cooling:
            self._started_at = now
            if self.text is None:
                self.status = "running"
            self._future = self._executor.submit(self._run, dict(payload))
        return self.text

    def _collect(self, now: float, payload: dict[str, Any]) -> bool:
        future = self._future
        if future is None or not future.done():
            return False
        self._future = None
        self.latency_ms = round((time.monotonic() - self._started_at) * 1000.0, 1)
        try:
            candidate = future.result()
        except Exception:  # noqa: BLE001 - narration is best effort
            candidate = None
        if candidate and numbers_supported(candidate, payload):
            self.text = candidate
            self._done_at = now
            self.status = "ok"
        elif candidate:
            self.rejected += 1
            self.status = "rejected"
        else:
            self.status = "unavailable"
        return True

    def _run(self, payload: dict[str, Any]) -> Optional[str]:
        return _chat(
            self.system_prompt,
            _prompt_content(payload),
            max_tokens=80,
            temperature=0.2,
        )

    def info(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "cached": bool(self.text),
            "latency_ms": self.latency_ms,
            "rejected": self.rejected,
        }
