# GridBalance-IoT — System Architecture & Mathematical Model

> **Course:** COM473 — Internet of Things and Industry 4.0 (Capstone Project, Istanbul Aydın University)  
> **Standards:** IEC 61851-1 Mode 3 (`6 A–32 A`), OCPP 1.6J & OCPP 2.0.1 (`SetChargingProfile`, `BootNotification`, `Heartbeat`, `TransactionEvent`, `GetVariables`/`SetVariables`, `NotifyReport`), MQTT v5 (QoS 1, LWT, TLS 1.3, Per-Device ACL), SHA-256 Hash-Chained Audit Log

---

## 1. 4-Tier Closed-Loop Architecture (2-Second Cycle)

```mermaid
flowchart LR
  subgraph Edge["Tier 1: Virtual / Physical Edge"]
    M["400V 3-Phase Feeder Meter"]
    E1["EVSE #1 (6-32A)"]
    E2["EVSE #2 (6-32A)"]
    E3["EVSE #3 (6-32A)"]
    E4["EVSE #4 (6-32A)"]
  end

  subgraph Broker["Tier 2: MQTT v5 Broker (Mosquitto)"]
    ACL["Per-Device Topic ACL + TLS 1.3 + LWT"]
  end

  subgraph Core["Tier 3: FastAPI Control Core"]
    LB["Phase-Aware Load Balancer (2s Loop)"]
    OCPP["OCPP 1.6J Mapper & WS Adapter"]
    DB["SQLite / TimescaleDB Audit"]
  end

  subgraph UI["Tier 4: Web Operator Console"]
    DASH["3-View Navbar Dashboard + WebSocket"]
    PROM["Prometheus /metrics & Audit Exports"]
  end

  M -->|"site1/meter/telemetry"| ACL
  E1 & E2 & E3 & E4 -->|"site1/evse/+/telemetry & LWT"| ACL
  ACL --> LB
  LB --> OCPP -->|"site1/evse/+/command"| ACL
  ACL --> E1 & E2 & E3 & E4
  LB --> DB
  LB <-->|"WebSocket /ws"| DASH
  Core --> PROM
```

---

## 2. Offline Fail-Safe & LWT Recovery Sequence (`< 6.0 s`)

```mermaid
sequenceDiagram
  participant EVSE as EVSE #2 (Edge)
  participant MQTT as Mosquitto v5 Broker
  participant Core as Control Core (FastAPI)
  participant UI as Web Operator Console

  EVSE->>MQTT: CONNECT (Will: site1/evse/evse-2/status = offline)
  EVSE->>MQTT: PUBLISH telemetry (every 2s)
  Note over EVSE,MQTT: Abrupt network drop / power loss
  MQTT->>Core: PUBLISH LWT (status = offline)
  Core->>Core: Immediately release 32 A reservation & rebalance
  Core->>MQTT: PUBLISH OCPP SetChargingProfile to active EVSEs
  Core->>UI: Push WebSocket snapshot + Warning Alert (< 0.5 s)
  Note over EVSE: Local 6s heartbeat timeout -> 6 A safe fallback
```

---

## 3. Mathematical Formulation

### A. Effective Feeder Limit & Thermal Derating
$$
I_{\text{eff}}(T_{\text{tx}}) = \begin{cases}
I_{\max} = 100.0\text{ A}, & T_{\text{tx}} \le 65^\circ\text{C} \\
\max\big(60.0,\; I_{\max} - (T_{\text{tx}} - 65.0)\big), & T_{\text{tx}} > 65^\circ\text{C}
\end{cases}
$$

### B. Net Base Load & Available EV Headroom (with Solar PV + BESS)
$$
I_{\text{net\_base}} = \max\big(0,\; I_{\text{base}} - I_{\text{solar}} - I_{\text{bess}}\big)
$$
$$
I_{\text{avail}} = \max\big(0,\; I_{\text{eff}} - I_{\text{net\_base}} - I_{\text{margin}}\big), \quad I_{\text{margin}} = 1.0\text{ A} \implies I_{\text{total}} \le 99.0\text{ A}
$$

### C. Phase-Aware Allocation (`L1`, `L2`, `L3`) & IEC 61851-1 `6 A` Floor
For each electrical phase $p \in \{L1, L2, L3\}$:
$$
\sum_{i \in \mathcal{A}_p} I_i \le I_{\text{avail}}
$$
If $|\mathcal{A}_p| \cdot 6.0\text{ A} > I_{\text{avail}}$ on any phase $p$, the highest-SoC vehicle on phase $p$ is temporarily paused (`PAUSED_BY_LB`, $I_i = 0\text{ A}$) so remaining sessions stay above the `6.0 A` IEC 61851-1 pilot floor. Remaining headroom is distributed via phase-safe water-filling weighted by $w_i = 1$ (`Equal`) or $w_i = (105 - \text{SoC}_i) \cdot \text{priority}_i$ (`SoC-Priority`), floored to `0.1 A`.

---

## 4. Modular Package Layout (`v3.34.0`)
All source modules enforce single-responsibility boundaries (`<= 485` lines per file) verified by `ruff`, `mypy`, Chromium Playwright E2E, and `tests/test_phases_89_96.py`:
- **Backend Control Core (`backend/`):** `main.py` (app + WebSocket wiring), `auth.py` (HS256 bearer RBAC), `control_core.py` (2 s loop state machine & multi-site activation), `telemetry_reporter.py` (billing, analytics, SHA-256 audit bundle, Prometheus `/metrics`), `load_balancer.py`, `forecaster.py`, `session_manager.py`, `ocpp_mapper.py`, `ocpp_ws.py` (OCPP 1.6J, 2.0.1 & ISO 15118 WS adapter), `scenario_orchestrator.py` (UCI/Kaggle + Campus 24h), `database.py` (migrations + SHA-256 chain), `mqtt_worker.py`.
- **REST Routers (`backend/routers/`):** `telemetry.py` (snapshots, datasets, forecasts, billing), `system.py` (`/api/system/*`, `/api/export/*`, `/api/auth/*`, `/metrics`, `/api/sites`), `control.py` (modes, scenarios, DER, voltage), `evse.py` (`/api/evse/*`, full OCPP 1.6J + 2.0.1 suite, bulk & phase balance), `security.py` (RBAC + API key + rate limiters).
- **Physical Edge & HIL (`edge_hw/`):** `esp32_mqtt_node.py` (`1 kHz` IEC 61851-1 PWM mapper), `modbus_meter.py` (3-phase Modbus TCP FC `0x04` bridge), `esp32_cp_pwm.ino` & `platformio.ini` (ESP32 C++ LEDC PWM firmware).
- **Web Operator Console (`frontend/`):** `index.html`, `styles.css`, `app.js` (live telemetry rendering & WS), `controls.js` (operator actions, RBAC login & site switching), `audit.js` (OCPP 1.6J/2.0.1 console, clickable modal inspector, alerts, scrubber, sessions), `chart.js`, `i18n.js`, `demo-state.js` & `demo-sim.js` (2 s browser closed-loop simulator + API mock).
