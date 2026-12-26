"""Pydantic schemas for MQTT telemetry, OCPP 1.6 smart-charging commands, and WebSocket UI."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AllocationMode(str, Enum):
    EQUAL = "equal"
    SOC_PRIORITY = "soc_priority"


class EVSEStatus(str, Enum):
    IDLE = "idle"
    CHARGING = "charging"
    PAUSED_BY_LB = "paused_by_lb"      # Temporarily paused to honor 6 A IEC 61851-1 floor
    FULL = "full"                      # Battery reached 100% SoC
    OFFLINE = "offline"                # LWT or 6s heartbeat timeout triggered


class MeterTelemetry(BaseModel):
    site_id: str = "site1"
    feeder_limit_a: float = 100.0
    base_load_a: float
    total_load_a: float
    voltage_v: float = 400.0
    timestamp: str = Field(default_factory=utc_now_iso)


class EVSETelemetry(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    evse_id: str
    status: EVSEStatus
    current_a: float = Field(ge=0.0, le=32.0)
    power_kw: float = Field(ge=0.0)
    soc_pct: float = Field(ge=0.0, le=100.0)
    target_soc_pct: float = Field(default=80.0, ge=10.0, le=100.0)
    departure_minutes: int = Field(default=120, ge=5, le=1440)
    priority: int = Field(default=1, ge=1, le=10)
    phases: int = Field(default=3, ge=1, le=3)
    assigned_phase: Literal["L1", "L2", "L3"] = "L1"
    v2g_enabled: bool = False
    v2g_discharge_a: float = Field(default=0.0, ge=0.0, le=16.0)
    allocated_limit_a: float = Field(default=32.0, ge=0.0, le=32.0)
    manual_cap_a: Optional[float] = Field(default=None, ge=6.0, le=32.0)
    profile_cap_a: Optional[float] = Field(default=None, ge=0.0, le=32.0)
    connected_vehicle: bool = True
    timestamp: str = Field(default_factory=utc_now_iso)


class OCPPChargingSchedulePeriod(BaseModel):
    startPeriod: int = 0
    limit: float
    numberPhases: int = 3


class OCPPChargingSchedule(BaseModel):
    chargingRateUnit: Literal["A", "W"] = "A"
    chargingSchedulePeriod: list[OCPPChargingSchedulePeriod]


class OCPPSetChargingProfile(BaseModel):
    connectorId: int
    csChargingProfiles: dict


class EVSECommand(BaseModel):
    evse_id: str
    allocated_limit_a: float = Field(ge=0.0, le=32.0)
    mode: Literal["charge", "pause"]
    valid_until: str
    ocpp_profile: Optional[dict] = None
    issued_at: str = Field(default_factory=utc_now_iso)


class AlertEvent(BaseModel):
    id: str
    severity: Literal["info", "warning", "critical"]
    source: str
    message: str
    operator: str = "system"
    timestamp: str = Field(default_factory=utc_now_iso)


class KPIMetrics(BaseModel):
    exceedance_pct: float = 0.0                # Target: 0% (<= 99 A on 100 A breaker)
    exceedance_count: int = 0
    total_cycles: int = 0
    last_throttle_latency_ms: float = 0.0      # Target: < 2000 ms
    avg_throttle_latency_ms: float = 0.0
    night_utilization_pct: float = 0.0         # Target: > 90%
    last_offline_recovery_s: Optional[float] = None  # Target: < 6.0 s


class ChargingSession(BaseModel):
    session_id: str
    evse_id: str
    started_at: str
    ended_at: Optional[str] = None
    energy_kwh: float = 0.0
    peak_current_a: float = 0.0
    throttle_events: int = 0
    status: Literal["active", "completed"] = "active"


class SystemSnapshot(BaseModel):
    timestamp: str = Field(default_factory=utc_now_iso)
    allocation_mode: AllocationMode
    feeder_limit_a: float
    effective_feeder_limit_a: float = 100.0
    voltage_v: float = 400.0
    grid_quality_status: str = "nominal"
    frequency_hz: float = 50.0
    power_factor: float = 0.98
    transformer_temp_c: float = 45.0
    safety_margin_a: float
    base_load_a: float
    solar_generation_a: float = 0.0
    bess_discharge_a: float = 0.0
    v2g_total_a: float = 0.0
    bess_soc_pct: float = 80.0
    net_base_load_a: float = 0.0
    managed_ev_load_a: float
    managed_total_a: float
    unmanaged_total_a: float
    managed_power_kw: float = 0.0
    unmanaged_power_kw: float = 0.0
    headroom_a: float
    phase_loads_a: dict[str, float] = Field(default_factory=lambda: {"L1": 0.0, "L2": 0.0, "L3": 0.0})
    phase_imbalance_a: float = 0.0
    auto_bess_enabled: bool = False
    auto_thermal_enabled: bool = False
    tariff_tier: str = "standard"
    tariff_rate_per_kwh: float = 3.20
    total_energy_kwh: float = 0.0
    estimated_cost_saved_tl: float = 0.0
    forecast: dict = Field(default_factory=dict)
    evses: list[EVSETelemetry]
    kpis: KPIMetrics
    alerts: list[AlertEvent]
    active_scenario: str = "custom"
    scenario_elapsed_s: Optional[float] = None
    dataset_hour: Optional[str] = None
    mqtt_connected: bool = False
    agent_mode: str = "shadow"
    agent_cap_a: Optional[float] = None
    agent_apply_count: int = 0
    admin_override: bool = False
    agent_insights: list[dict] = Field(default_factory=list)
