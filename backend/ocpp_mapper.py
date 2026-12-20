"""OCPP 1.6 Smart Charging Profile mapper (SetChargingProfile)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from shared.config import GRID_CONFIG
from shared.models import EVSECommand


def build_ocpp_set_charging_profile(
    connector_id: int,
    limit_a: float,
    valid_seconds: int = 10,
    phases: int = 3,
) -> dict:
    """Build an OCPP 1.6 SetChargingProfile.req payload for a connector."""
    now = datetime.now(timezone.utc)
    valid_to = now + timedelta(seconds=valid_seconds)
    rounded_limit = round(max(0.0, min(GRID_CONFIG.evse_max_current_a, limit_a)), 1)
    number_phases = 1 if phases == 1 else 3

    return {
        "action": "SetChargingProfile",
        "connectorId": connector_id,
        "csChargingProfiles": {
            "chargingProfileId": 100 + connector_id,
            "stackLevel": 1,
            "chargingProfilePurpose": "TxProfile",
            "chargingProfileKind": "Absolute",
            "validFrom": now.isoformat(),
            "validTo": valid_to.isoformat(),
            "chargingSchedule": {
                "chargingRateUnit": "A",
                "chargingSchedulePeriod": [
                    {
                        "startPeriod": 0,
                        "limit": rounded_limit,
                        "numberPhases": number_phases,
                    }
                ],
            },
        },
    }


def create_evse_command(
    evse_id: str,
    connector_id: int,
    allocated_limit_a: float,
    valid_seconds: int = 10,
    phases: int = 3,
) -> EVSECommand:
    """Create a complete EVSECommand with embedded OCPP 1.6 smart-charging profile."""
    valid_until = (datetime.now(timezone.utc) + timedelta(seconds=valid_seconds)).isoformat()
    mode: Literal["charge", "pause"] = "pause" if allocated_limit_a < GRID_CONFIG.evse_min_current_a else "charge"
    limit = 0.0 if mode == "pause" else round(allocated_limit_a, 1)

    return EVSECommand(
        evse_id=evse_id,
        allocated_limit_a=limit,
        mode=mode,
        valid_until=valid_until,
        ocpp_profile=build_ocpp_set_charging_profile(connector_id, limit, valid_seconds, phases=phases),
    )
