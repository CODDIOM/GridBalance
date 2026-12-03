# GridBalance-IoT

**Smart EV Charging Load Balancing System** — COM473 (Internet of Things and Industry 4.0) Capstone Project, Istanbul Aydın University.

## Architecture (2-Second Closed Loop)
1. **Virtual Edge (`simulators/`):** Python `asyncio` agents modeling **EVSE #1–#4** (IEC 61851-1 Mode 3, 6 A–32 A) and a **400 V 3-Phase Building Feeder Meter** (`100 A` main breaker).
2. **MQTT v5 Broker (`infra/mosquitto/`):** Mosquitto v5 with per-device topic ACLs, TLS 1.3 certificate generator, QoS 1, and **Last Will and Testament (LWT)** + 6 s heartbeat timeout fail-safe.
3. **Control Core (`backend/`):** FastAPI service running the 2 s dynamic load-balancing engine (`Equal` & `SoC-Priority` modes), **OCPP 1.6 `SetChargingProfile`** mapping, SQLite/TimescaleDB-compatible audit logging, and real-time KPI tracking.
4. **Web Operator Console (`frontend/`):** WebSocket-driven dashboard with live 100 A feeder gauge, **GridBalance-IoT vs. Unmanaged** chart, per-EVSE controls, and one-click **60-Second Stress Test**.

## Quick Start

```bash
# 1. Install dependencies
uv sync --extra dev

# 2. Run the full simulation (Mosquitto + FastAPI + Simulators)
uv run python scripts/run_demo.py
```

Open **http://127.0.0.1:8000** in your browser.

## Run Tests

```bash
uv run pytest -v
```
