"""Intent scoring, entity extraction, and short-term memory for the GridBalance copilot.

The copilot used to route a question by the first keyword group that matched, so
``"are all chargers online?"`` could be captured by the ``online`` keyword of the offline intent
while ``"peki 60 A?"`` (a follow-up) matched nothing at all. This module replaces that with:

* **Keyword scoring** - every group collects a specificity-weighted score instead of a boolean,
  and an explicit prior breaks ties in a documented order.
* **Entity bonuses/penalties** - a detected amperage or charger id only counts for the intent that
  can actually use it.
* **Turn memory** - a bounded, TTL-limited session store keeps the last intents and entities so
  follow-up questions ("and evse-3?", "peki 60 A?") inherit their subject.

Everything is deterministic and side-effect free apart from the session store, so the static
browser demo can mirror it exactly (``frontend/agent-copilot.js``).
"""

from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any, Optional

MAX_SESSIONS = 32
SESSION_TTL_S = 900.0
MAX_TURNS = 6
CONTEXT_TTL_S = 300.0

# Intent priors: higher wins a tie, and the order below is the documented fallback order.
INTENT_PRIORS: dict[str, float] = {
    "apply": 0.60,
    "dismiss": 0.55,
    "evse": 0.50,
    "action": 0.45,
    "explain": 0.40,
    "plan": 0.35,
    "cost": 0.30,
    "forecast": 0.25,
    "offline": 0.22,
    "bess": 0.20,
    "safety": 0.18,
    "help": 0.15,
    "status": 0.10,
}

INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "apply": (
        "apply",
        "apply plan",
        "apply the plan",
        "autopilot",
        "otopilot",
        "do it",
        "go ahead",
        "execute",
        "make it so",
        "uygula",
        "planı uygula",
        "plani uygula",
        "otopilotu aç",
        "otopilotu ac",
        "otopilotu kapat",
        "onayla",
        "kabul et",
        "hemen yap",
        "gerçekleştir",
    ),
    "dismiss": ("dismiss", "ignore", "skip it", "yok say", "gerek yok", "vazgeç", "vazgec"),
    "action": (
        "cap",
        "limit",
        "throttle",
        "set to",
        "sınırla",
        "sinirla",
        "ayarla",
        "düşür",
        "dusur",
    ),
    "evse": ("evse", "charger", "charging station", "şarj cihaz", "sarj cihaz"),
    "explain": ("why", "explain", "reason", "justify", "neden", "açıkla", "acikla", "gerekçe", "gerekce"),
    "plan": (
        "plan",
        "schedule",
        "when should",
        "overnight",
        "tonight",
        "program",
        "zamanla",
        "planı",
        "plani",
        "gece boyu",
        "ne zaman şarj",
        "ne zaman sarj",
    ),
    "cost": ("cost", "tariff", "price", "saving", "kwh", "maliyet", "tarife", "tasarruf"),
    "forecast": ("forecast", "predict", "congestion", "tahmin", "öngörü", "ongoru", "risk"),
    "offline": (
        "offline",
        "online",
        "lwt",
        "disconnected",
        "heartbeat",
        "kopuk",
        "çevrimdışı",
        "cevrimdisi",
        "çevrimiçi",
        "cevrimici",
    ),
    "bess": ("bess", "battery", "batarya", "storage", "solar", "güneş", "gunes"),
    "safety": ("safe", "safety", "breaker", "envelope", "margin", "güvenlik", "sigorta"),
    "help": ("help", "what can you", "yardım", "yardim", "komut"),
    "status": ("headroom", "status", "durum", "how much", "current load", "yük", "yuk", "total"),
}

_WORD_CHARS = re.compile(r"^\w+$")
_AMPS = re.compile(r"(\d+(?:\.\d+)?)\s*(?:a\b|amp|amper)")
_EVSE = re.compile(r"evse[\s_-]?(\d+)")
_CHARGER = re.compile(r"(?:charger|şarj|sarj)\s*#?\s*(\d+)")
_TL = re.compile(r"(?<!\w)tl(?!\w)")
_WORDS = re.compile(r"[a-zçğıöşü0-9]+")


def normalise(text: str) -> str:
    """Lower-case and collapse whitespace so keyword matching is stable."""
    return re.sub(r"\s+", " ", str(text).strip().lower())


def keyword_hit(text: str, keyword: str) -> bool:
    """Match long phrases as substrings and short single words on token boundaries.

    Boundary matching stops ``"no"`` from matching ``"now"`` and ``"online"`` from matching
    ``"offline"`` when both groups are scored at once.
    """
    if " " in keyword or not _WORD_CHARS.match(keyword) or len(keyword) > 6:
        return keyword in text
    return re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", text) is not None


def extract_entities(text: str) -> dict[str, Any]:
    """Pull the numbers and charger ids a question talks about."""
    amps = _AMPS.search(text)
    evse = _EVSE.search(text) or _CHARGER.search(text)
    return {
        "amps": float(amps.group(1)) if amps else None,
        "evse_id": f"evse-{int(evse.group(1))}" if evse else None,
        "mentions_cost": any(keyword_hit(text, k) for k in INTENT_KEYWORDS["cost"]) or bool(_TL.search(text)),
    }


def score_intents(text: str, entities: dict[str, Any], context: dict[str, Any]) -> dict[str, float]:
    """Score every intent group; returns the full table so callers can show their work."""
    words = _WORDS.findall(text)
    scores: dict[str, float] = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        score = 0.0
        for keyword in keywords:
            if keyword_hit(text, keyword):
                score += 0.6 + min(1.0, len(keyword) / 20.0)
        scores[intent] = score

    # Entities only help the intent that can consume them.
    if entities.get("amps") is not None:
        scores["action"] += 1.6
        scores["apply"] += 0.2
    if entities.get("evse_id"):
        scores["evse"] += 1.6
        scores["action"] += 0.3
    if entities.get("mentions_cost"):
        scores["cost"] += 0.4
    # "are all chargers online?" talks about a charger, but the question is about link state.
    if any(keyword_hit(text, k) for k in ("online", "offline", "heartbeat", "lwt", "kopuk", "çevrimiçi", "çevrimdışı")):
        scores["offline"] += 0.35

    # Short follow-ups inherit the previous subject; long questions must stand alone. The bonus is
    # deliberately smaller than one keyword match, so a fresh question always outranks memory.
    previous = str(context.get("last_intent") or "")
    try:
        age_s = float(context.get("age_s") or 0.0)
    except (TypeError, ValueError):
        age_s = 0.0
    follow_up = len(words) <= 5 and age_s <= CONTEXT_TTL_S
    explicit = max((s for i, s in scores.items() if i not in ("status",)), default=0.0) > 0.0
    if follow_up and previous:
        # Memory fills gaps only: a question with its own keywords never inherits a subject.
        if previous in scores and not explicit:
            scores[previous] += 1.0
        if previous == "action" and entities.get("amps") is not None:
            scores["action"] += 1.0

    # A bare "apply"/"dismiss" must not steal a question that names an action and an amperage.
    if scores["action"] >= 1.6 and not entities.get("amps"):
        scores["apply"] -= 0.4
    return {intent: round(score, 3) for intent, score in scores.items()}


def classify(text: str, context: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Pick the best-scoring intent and explain the decision."""
    context = context or {}
    normalised = normalise(text)
    entities = extract_entities(normalised)
    scores = score_intents(normalised, entities, context)
    # Highest score wins; the prior only breaks ties, so behaviour stays predictable.
    best = max(scores, key=lambda intent: (scores[intent], INTENT_PRIORS.get(intent, 0.0)))
    if scores[best] <= 0.0:
        best = "status"
    runner_up = sorted(
        (s for i, s in scores.items() if i != best),
        reverse=True,
    )
    confidence = 0.80 + min(0.15, 0.03 * scores[best])
    if runner_up and runner_up[0] > 0.0:
        margin = (scores[best] - runner_up[0]) / max(1.0, scores[best])
        confidence = 0.78 + 0.18 * max(0.0, margin) + min(0.04, 0.02 * scores[best])
    return {
        "intent": best,
        "confidence": round(min(0.97, confidence), 2),
        "entities": entities,
        "scores": scores,
    }


@dataclass
class Turn:
    """One question/answer pair kept for follow-up resolution."""

    question: str
    intent: str
    entities: dict[str, Any] = field(default_factory=dict)
    insight_id: Optional[str] = None
    cap_a: Optional[float] = None
    evse_id: Optional[str] = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "intent": self.intent,
            "insight_id": self.insight_id,
            "cap_a": self.cap_a,
            "evse_id": self.evse_id,
        }


class Session:
    """Bounded conversation memory for one operator browser tab."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.turns: deque[Turn] = deque(maxlen=MAX_TURNS)
        self.updated_at = time.time()

    def record(self, turn: Turn) -> None:
        self.turns.append(turn)
        self.updated_at = time.time()

    def context(self) -> dict[str, Any]:
        """Compact view used by :func:`classify` and by follow-up answers."""
        last = self.turns[-1] if self.turns else None
        caps = [t.cap_a for t in self.turns if t.cap_a is not None]
        evses = [t.evse_id for t in self.turns if t.evse_id]
        insights = [t.insight_id for t in self.turns if t.insight_id]
        return {
            "session_id": self.session_id,
            "age_s": round(time.time() - self.updated_at, 1),
            "turns": len(self.turns),
            "last_intent": last.intent if last else None,
            "last_question": last.question if last else None,
            "last_cap_a": caps[-1] if caps else None,
            "last_evse_id": evses[-1] if evses else None,
            "last_insight_id": insights[-1] if insights else None,
        }

    def summary(self) -> dict[str, Any]:
        return {**self.context(), "history": [t.as_dict() for t in self.turns]}


class SessionStore:
    """Thread-safe, size- and TTL-bounded session map (the control core is multi-threaded)."""

    def __init__(self, max_sessions: int = MAX_SESSIONS, ttl_s: float = SESSION_TTL_S) -> None:
        self.max_sessions = max_sessions
        self.ttl_s = ttl_s
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def _evict(self, now: float) -> None:
        for session_id, session in list(self._sessions.items()):
            if now - session.updated_at > self.ttl_s:
                del self._sessions[session_id]
        while len(self._sessions) > self.max_sessions:
            self._sessions.popitem(last=False)

    def get(self, session_id: str = "default") -> Session:
        key = (session_id or "default")[:64]
        now = time.time()
        with self._lock:
            self._evict(now)
            session = self._sessions.get(key)
            if session is None:
                session = Session(key)
                self._sessions[key] = session
            self._sessions.move_to_end(key)
            return session

    def reset(self, session_id: Optional[str] = None) -> int:
        with self._lock:
            if session_id is None:
                count = len(self._sessions)
                self._sessions.clear()
                return count
            return 1 if self._sessions.pop(session_id, None) is not None else 0

    def __len__(self) -> int:
        return len(self._sessions)
