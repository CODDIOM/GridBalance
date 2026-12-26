"""OCPP 2.0.1 Smart Charging profile engine (SetChargingProfile / ClearChargingProfile / GetCompositeSchedule).

Software-only and deterministic: profiles are stored per control core in a bounded in-memory
store, converted to ampere limits, and composed safely. Limits are constrained to the
IEC 61851-1 envelope (0 A = pause, or 6 A - 32 A); anything between 0 and 6 A or above 32 A is
rejected instead of silently clamping. The live load balancer treats an active profile as a per-EVSE
cap on top of the BMS taper and operator manual cap, so charging profiles can only lower a
connector's limit - never override the 100 A feeder / 99 A safety margin.
"""

from __future__ import annotations

import copy
import math
import threading
import time
from datetime import datetime, timezone
from typing import Any

MIN_A = 6.0
MAX_A = 32.0
MAX_PROFILES_PER_EVSE = 64
MAX_PERIODS = 48
PURPOSES = (
    "ChargingStationMaxProfile",
    "ChargingStationExternalConstraints",
    "TxDefaultProfile",
    "TxProfile",
)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(raw: Any) -> float | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        text = raw.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (TypeError, ValueError):
        return None


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def limit_to_amps(limit: float, unit: str, number_phases: int, voltage_v: float = 400.0) -> float:
    """Convert a ChargingSchedule period limit to amperes (W on 3-phase or 1-phase 400 V system)."""
    if str(unit).upper() == "W":
        divisor = (math.sqrt(3.0) * voltage_v) if number_phases >= 3 else (voltage_v / math.sqrt(3.0))
        return limit / divisor
    return limit


def validate_charging_profile(raw: Any, connector_id: int = 1) -> tuple[bool, str, dict[str, Any] | None]:
    """Validate and normalise an OCPP SetChargingProfile payload into a stored profile dict."""
    if not isinstance(raw, dict):
        return False, "chargingProfile must be an object", None
    src: dict[str, Any] = raw["chargingProfile"] if isinstance(raw.get("chargingProfile"), dict) else raw
    profile_id_raw = src.get("chargingProfileId", src.get("id", src.get("profileId")))
    profile_id = int(profile_id_raw) if isinstance(profile_id_raw, int) and not isinstance(profile_id_raw, bool) else -1
    if profile_id <= 0:
        return False, "chargingProfileId must be a positive integer", None
    stack_raw = src.get("stackLevel", 0)
    stack_level = int(stack_raw) if isinstance(stack_raw, int) and not isinstance(stack_raw, bool) else -1
    if not 0 <= stack_level <= 9:
        return False, "stackLevel must be between 0 and 9", None
    purpose = str(src.get("chargingProfilePurpose", "TxDefaultProfile"))
    if purpose not in PURPOSES:
        return False, f"unknown chargingProfilePurpose '{purpose}'", None
    kind = str(src.get("chargingProfileKind", "Absolute"))
    if kind not in ("Absolute", "Recurring", "Relative"):
        return False, f"unknown chargingProfileKind '{kind}'", None

    now_ts = time.time()
    valid_from_raw = src.get("validFrom")
    valid_to_raw = src.get("validTo")
    valid_from_ts = _parse_iso(valid_from_raw) if valid_from_raw is not None else None
    valid_to_ts = _parse_iso(valid_to_raw) if valid_to_raw is not None else None
    if valid_from_raw is not None and valid_from_ts is None:
        return False, "validFrom must be an ISO-8601 timestamp", None
    if valid_to_raw is not None and valid_to_ts is None:
        return False, "validTo must be an ISO-8601 timestamp", None
    if valid_from_ts is not None and valid_to_ts is not None and valid_to_ts <= valid_from_ts:
        return False, "validTo must be after validFrom", None
    if valid_to_ts is not None and valid_to_ts <= now_ts:
        return False, "profile is already expired", None

    schedule = src.get("chargingSchedule")
    if isinstance(schedule, list):
        schedule = schedule[0] if schedule else None
    if not isinstance(schedule, dict):
        return False, "chargingSchedule must be an object", None
    unit = str(schedule.get("chargingRateUnit", "A")).upper()
    if unit not in ("A", "W"):
        return False, "chargingRateUnit must be A or W", None
    raw_periods = schedule.get("chargingSchedulePeriod")
    if not isinstance(raw_periods, list) or not raw_periods or len(raw_periods) > MAX_PERIODS:
        return False, f"chargingSchedulePeriod must contain 1-{MAX_PERIODS} periods", None

    periods: list[dict[str, Any]] = []
    seen_starts: set[int] = set()
    for item in raw_periods:
        if not isinstance(item, dict):
            return False, "charging schedule period must be an object", None
        start_raw = item.get("startPeriod", 0)
        if isinstance(start_raw, bool) or not isinstance(start_raw, (int, float)) or start_raw < 0:
            return False, "startPeriod must be a non-negative number", None
        start = int(start_raw)
        if start in seen_starts:
            return False, "duplicate startPeriod values", None
        seen_starts.add(start)
        limit_raw = _number(item.get("limit"))
        if limit_raw is None or limit_raw < 0:
            return False, "period limit must be a non-negative number", None
        phases_raw = item.get("numberPhases", 3)
        number_phases = int(phases_raw) if isinstance(phases_raw, int) and not isinstance(phases_raw, bool) and 1 <= phases_raw <= 3 else -1
        if number_phases < 0:
            return False, "numberPhases must be 1, 2 or 3", None
        amps = round(limit_to_amps(limit_raw, unit, number_phases), 1)
        if amps > MAX_A + 1e-6:
            return False, f"period limit {amps:.1f} A exceeds 32 A connector maximum", None
        if 0 < amps < MIN_A - 1e-6:
            return False, f"period limit {amps:.1f} A is below the 6 A IEC 61851-1 floor (use 0 to pause)", None
        periods.append(
            {
                "startPeriod": start,
                "limit_a": round(max(0.0, amps), 1),
                "numberPhases": number_phases,
            }
        )
    periods.sort(key=lambda p: p["startPeriod"])

    conn_raw = src.get("connectorId", connector_id)
    conn = int(conn_raw) if isinstance(conn_raw, int) and not isinstance(conn_raw, bool) else -1
    if conn < 0:
        return False, "connectorId must be a non-negative integer", None
    installed_ts = now_ts
    profile: dict[str, Any] = {
        "chargingProfileId": profile_id,
        "connectorId": conn,
        "stackLevel": stack_level,
        "chargingProfilePurpose": purpose,
        "chargingProfileKind": kind,
        "validFrom": valid_from_raw,
        "validTo": valid_to_raw,
        "validFromTs": valid_from_ts,
        "validToTs": valid_to_ts,
        "installedAt": _iso(installed_ts),
        "installedTs": installed_ts,
        "chargingRateUnit": "A",
        "originalUnit": unit,
        "periods": periods,
    }
    return True, "", profile


def _schedule_limit(profile: dict[str, Any], now_ts: float) -> tuple[float, int] | None:
    periods = profile.get("periods") or []
    if not periods:
        return None
    anchor = profile.get("validFromTs") or profile.get("installedTs") or 0.0
    elapsed = max(0.0, now_ts - float(anchor))
    chosen = periods[0]
    for period in periods:
        if float(period.get("startPeriod", 0)) <= elapsed:
            chosen = period
    return float(chosen["limit_a"]), int(chosen.get("numberPhases", 3))


def _is_active(profile: dict[str, Any], now_ts: float) -> bool:
    start = profile.get("validFromTs")
    end = profile.get("validToTs")
    if start is not None and now_ts < float(start):
        return False
    if end is not None and now_ts > float(end):
        return False
    return True


def _effective_cap(profiles: list[dict[str, Any]], now_ts: float) -> tuple[float | None, dict[str, Any] | None, int]:
    """Compose active profiles: highest stack wins per purpose, then the minimum across purposes."""
    by_purpose: dict[str, dict[str, Any]] = {}
    for profile in profiles:
        if not _is_active(profile, now_ts):
            continue
        purpose = str(profile.get("chargingProfilePurpose", "TxDefaultProfile"))
        current = by_purpose.get(purpose)
        if current is None or (int(profile.get("stackLevel", 0)), int(profile.get("chargingProfileId", 0))) > (
            int(current.get("stackLevel", 0)),
            int(current.get("chargingProfileId", 0)),
        ):
            by_purpose[purpose] = profile
    best: tuple[float, dict[str, Any], int] | None = None
    for profile in by_purpose.values():
        resolved = _schedule_limit(profile, now_ts)
        if resolved is None:
            continue
        limit_a, phases = resolved
        if best is None or limit_a < best[0] - 1e-9 or (
            abs(limit_a - best[0]) <= 1e-9 and int(profile.get("stackLevel", 0)) > int(best[1].get("stackLevel", 0))
        ):
            best = (limit_a, profile, phases)
    if best is None:
        return None, None, 3
    return round(best[0], 1), best[1], best[2]


class ProfileStore:
    """In-memory per-EVSE charging profile store with stacked/composite evaluation."""

    def __init__(self) -> None:
        self._profiles: dict[str, list[dict[str, Any]]] = {}
        self._lock = threading.RLock()

    def set(self, evse_id: str, profile: dict[str, Any]) -> tuple[bool, str]:
        with self._lock:
            existing = self._profiles.setdefault(evse_id, [])
            pid = int(profile["chargingProfileId"])
            stack = int(profile["stackLevel"])
            purpose = str(profile["chargingProfilePurpose"])
            connector = int(profile["connectorId"])
            kept = [
                p
                for p in existing
                if int(p["chargingProfileId"]) != pid
                and not (
                    int(p["stackLevel"]) == stack
                    and str(p["chargingProfilePurpose"]) == purpose
                    and int(p["connectorId"]) == connector
                )
            ]
            if len(kept) >= MAX_PROFILES_PER_EVSE:
                return False, f"profile store limit ({MAX_PROFILES_PER_EVSE}) reached"
            kept.append(copy.deepcopy(profile))
            self._profiles[evse_id] = kept
            return True, ""

    def clear(
        self,
        evse_id: str,
        profile_id: int | None = None,
        connector_id: int | None = None,
        purpose: str | None = None,
        stack_level: int | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            existing = self._profiles.get(evse_id, [])
            removed: list[dict[str, Any]] = []
            kept: list[dict[str, Any]] = []
            for profile in existing:
                match = (
                    (profile_id is None or int(profile["chargingProfileId"]) == profile_id)
                    and (connector_id is None or int(profile["connectorId"]) == connector_id)
                    and (purpose is None or str(profile["chargingProfilePurpose"]) == purpose)
                    and (stack_level is None or int(profile["stackLevel"]) == stack_level)
                )
                if match:
                    removed.append(profile)
                else:
                    kept.append(profile)
            self._profiles[evse_id] = kept
            return removed

    def profiles(self, evse_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(p) for p in self._profiles.get(evse_id, [])]

    def active(self, evse_id: str, now_ts: float | None = None, connector_id: int | None = None) -> tuple[float | None, dict[str, Any] | None]:
        now = time.time() if now_ts is None else now_ts
        with self._lock:
            profiles = [p for p in self._profiles.get(evse_id, []) if connector_id in (None, 0) or int(p["connectorId"]) in (0, connector_id)]
        cap, controlling, _ = _effective_cap(profiles, now)
        return cap, controlling

    def composite(
        self,
        evse_id: str,
        connector_id: int = 0,
        duration_s: int = 3600,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        now = time.time() if now_ts is None else now_ts
        duration = max(1, min(86400, int(duration_s)))
        with self._lock:
            stored = [p for p in self._profiles.get(evse_id, []) if connector_id == 0 or int(p["connectorId"]) in (0, connector_id)]
        relevant = [p for p in stored if _is_active(p, now) or (p.get("validFromTs") is not None and now < float(p["validFromTs"]) <= now + duration)]
        boundaries: set[int] = {0, duration}
        for profile in relevant:
            anchor = float(profile.get("validFromTs") or profile.get("installedTs") or now)
            for period in profile.get("periods") or []:
                offset = anchor + float(period.get("startPeriod", 0)) - now
                if 0 < offset < duration:
                    boundaries.add(int(round(offset)))
            for key in ("validFromTs", "validToTs"):
                ts = profile.get(key)
                if ts is not None and 0 < float(ts) - now < duration:
                    boundaries.add(int(round(float(ts) - now)))
        points = sorted(boundaries)
        periods_out: list[dict[str, Any]] = []
        for idx, start in enumerate(points):
            if start >= duration:
                continue
            cap, controlling, phases = _effective_cap(relevant, now + start)
            if cap is None:
                continue
            if periods_out and abs(float(periods_out[-1]["limit"]) - cap) < 1e-9:
                continue
            periods_out.append({"startPeriod": start, "limit": cap, "numberPhases": phases})
        return {
            "connectorId": connector_id,
            "scheduleStart": _iso(now),
            "chargingSchedule": {
                "chargingRateUnit": "A",
                "duration": duration,
                "startSchedule": _iso(now),
                "chargingSchedulePeriod": periods_out,
            },
        }


def profile_cap_a(store: ProfileStore, evse_id: str, now_ts: float | None = None) -> float | None:
    """Per-EVSE ampere cap enforced by the load balancer (0.0 pauses, None = no OCPP cap)."""
    cap, _ = store.active(evse_id, now_ts=now_ts)
    if cap is None:
        return None
    return round(max(0.0, min(MAX_A, cap)), 1)
