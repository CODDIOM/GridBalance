"""System-wide electrical, protocol, and control-loop constants for GridBalance-IoT."""

import os
from dataclasses import dataclass
from pathlib import Path

# Single source of truth for the public application version reported by every API surface.
APP_VERSION = "3.104.0"


@dataclass(frozen=True)
class GridConfig:
    site_id: str = "site1"
    feeder_limit_a: float = 100.0        # 100 A per-phase main breaker
    safety_margin_a: float = 1.0         # Keep total <= 99.0 A (0% exceedance target)
    voltage_v: float = 400.0             # 400 V three-phase line-to-line
    evse_min_current_a: float = 6.0      # IEC 61851-1 Mode 3 minimum pilot floor
    evse_max_current_a: float = 32.0     # IEC 61851-1 Mode 3 maximum standard AC
    control_loop_interval_s: float = 2.0 # 2-second closed-loop control cycle
    heartbeat_timeout_s: float = 6.0     # 6-second offline fail-safe timeout
    evse_count: int = 4
    default_battery_kwh: float = 60.0


GRID_CONFIG = GridConfig()

# MQTT Topic Schema (Section 4.1 of Proposal)
TOPIC_METER_TELEMETRY = f"{GRID_CONFIG.site_id}/meter/telemetry"
TOPIC_EVSE_TELEMETRY_WILDCARD = f"{GRID_CONFIG.site_id}/evse/+/telemetry"
TOPIC_EVSE_STATUS_WILDCARD = f"{GRID_CONFIG.site_id}/evse/+/status"
TOPIC_ALERTS = f"{GRID_CONFIG.site_id}/alerts"


def topic_evse_telemetry(evse_id: str) -> str:
    return f"{GRID_CONFIG.site_id}/evse/{evse_id}/telemetry"


def topic_evse_command(evse_id: str) -> str:
    return f"{GRID_CONFIG.site_id}/evse/{evse_id}/command"


def topic_evse_status(evse_id: str) -> str:
    return f"{GRID_CONFIG.site_id}/evse/{evse_id}/status"


def three_phase_kw(current_a: float, voltage_v: float = GRID_CONFIG.voltage_v) -> float:
    """Compute 3-phase active power in kW: P = sqrt(3) * V_LL * I / 1000."""
    return round((1.7320508075688772 * voltage_v * current_a) / 1000.0, 2)


def load_dotenv(env_path: Path) -> None:
    """Populate unset environment variables from a local git-ignored `.env` file."""
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and val:
            os.environ.setdefault(key, val)


def bms_taper_cap_a(soc_pct: float) -> float:
    """CC/CV onboard charger taper: 32 A <= 80% SoC, linear taper to 6 A at 100% SoC."""
    if soc_pct <= 80.0:
        return GRID_CONFIG.evse_max_current_a
    ratio = min(1.0, max(0.0, (soc_pct - 80.0) / 20.0))
    return round(
        max(
            GRID_CONFIG.evse_min_current_a,
            GRID_CONFIG.evse_max_current_a - ratio * (GRID_CONFIG.evse_max_current_a - GRID_CONFIG.evse_min_current_a),
        ),
        1,
    )
