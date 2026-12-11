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

## 4. AI Ops Agent & Agent Lab (`v3.45.0`)

The agent is a deterministic **perceive → reason → act** loop (`off / shadow / auto`) over ten ranked rules (`backend/agent_rules.py`). Each insight carries severity, confidence, an evidence bundle and an optional guardrailed action (`backend/agent_actions.py`, clamped to IEC 61851-1 `6–32 A`, `<= 99 A` feeder and `20 A` BESS). Three supporting surfaces close the loop:

- **What-if sandbox (`backend/whatif_engine.py`):** deep-copies the fleet, re-runs the real phase-aware allocator for a proposed cap / BESS discharge / dispatch mode / phase rebalance, and returns `before / after / delta / per_evse` plus a feasibility verdict. The live dispatch state is never mutated; a feasible plan can then be promoted to a live fleet cap through `POST /api/agent/cap`.
- **Outcome memory (`backend/agent_memory.py`, `backend/agent_outcomes_db.py`):** every executed action persists its measured headroom, managed current and cost in the `agent_outcomes` table (migration `004_agent_outcomes`). A Beta-style shrinkage estimator blends each rule's static confidence with its measured success rate (`posterior = (successes + 4·base) / (samples + 4)`), so confident rules lose authority only as evidence accumulates.
- **NL ops copilot (`backend/agent_copilot.py`):** a bilingual (EN/TR) deterministic intent router for status, explanation, cost, safety, forecast, BESS/solar, offline and per-EVSE questions, plus `cap the feeder at N A` what-if actions. The same router runs in the browser (`frontend/agent-copilot.js`) for static GitHub Pages parity; optional LLM polishing never blocks the deterministic answer.

REST surface: `GET /api/agent/status`, `POST /api/agent/run|apply|autonomy|cap|whatif|ask`, `GET|DELETE /api/agent/memory|log`. The Agent Lab UI (`frontend/agent-lab.js`) renders the sandbox, copilot chips and the outcome-memory history with a clear action.

---

## 5. Production Security & Operations (`v3.49.0`)

- **Fail-closed authentication (`backend/settings.py`, `backend/auth.py`, `backend/routers/security.py`, `backend/main.py`):** `GRIDBALANCE_ENV=production` rejects startup unless a `GRIDBALANCE_*_KEY`, `GRIDBALANCE_JWT_SECRET` and explicit `GRIDBALANCE_CORS_ORIGINS` are set. A middleware requires a bearer token or `X-API-Key` for every `/api/*` route except `/api/health`, `/api/health/ready` and `/api/auth/login`; `/ws` and `/ocpp/{evse}` are also rejected without credentials. With no keys configured, production returns `401` instead of granting admin.
- **Shared rate limiting (`backend/rate_limit_store.py`):** write counters live in the `rate_limit_windows` table (migration `005_rate_limit_windows`) with an atomic upsert, so multiple uvicorn workers/processes enforce a single `GRIDBALANCE_RATE_LIMIT_RPM` quota; `X-Forwarded-For` is honored behind a proxy. The in-process window remains only as a fallback if the database is unavailable.
- **Readiness (`GET /api/health/ready`):** probes the database (`SELECT 1`), MQTT and control-loop freshness (`<= 6 s` since the last cycle after a `15 s` startup grace); returns `503` accordingly.
- **Database fail-fast:** if `DATABASE_URL` is configured but unreachable, production aborts startup instead of silently writing to a local SQLite file.
- **Docs exposure:** `/docs`, `/redoc` and `/openapi.json` are enabled in development and opt-in in production via `GRIDBALANCE_ENABLE_DOCS=1`.
- **Versioning:** `shared/config.py::APP_VERSION` is the single source for FastAPI/OpenAPI, `/api/health`, `/api/summary`, `/api/benchmark` and the endpoint catalog.
- **Container:** unprivileged `gridbalance` user, no `uv` at runtime (`.venv/bin/uvicorn`), Docker `HEALTHCHECK`; `docker-compose.yml` adds restart policy, healthcheck and env-overridable RBAC/TLS settings.
- **Retention (`backend/retention_db.py`):** an hourly background task prunes telemetry (`GRIDBALANCE_RETENTION_TELEMETRY_DAYS=7`), completed sessions (`365`) and agent outcomes (`90`); running sessions and the SHA-256 audit chain are preserved, and `0` disables a window.
- **Single controller:** each process runs its own 2 s control loop and MQTT client, so the deployment runs exactly one control-core replica; the app warns when `WEB_CONCURRENCY`/`UVICORN_WORKERS` exceeds 1.
- **Observability (`backend/logging_config.py`, `backend/main.py`):** every response carries a sanitized `X-Request-ID`; access logs include request id, method, path, status, duration and client. `GRIDBALANCE_LOG_JSON=1` emits one JSON object per line for log shippers.
- **Backups (`backend/backup.py`, `scripts/backup_db.py`):** SQLite uses the online backup API with `PRAGMA integrity_check` (safe while the 2 s loop runs); PostgreSQL uses `pg_dump --format=custom`; optional gzip. When `GRIDBALANCE_BACKUP_DIR` is configured, a background task writes a timestamped archive every `GRIDBALANCE_BACKUP_INTERVAL_HOURS` and prunes all but the newest `GRIDBALANCE_BACKUP_KEEP`; admins can also call `POST /api/system/backup` and `GET /api/system/backups`. Restore steps are documented in the README.
- **Response headers (`backend/main.py`):** every response gets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a restrictive `Permissions-Policy`; production adds `Strict-Transport-Security`. In production `/metrics` is protected by the same read-authentication middleware as `/api/*`.
- **Metrics & alerting (`backend/telemetry_reporter.py`, `infra/monitoring/`):** `/metrics` exports the business KPIs plus operational gauges (`gridbalance_up`, `_database_up`, `_mqtt_connected`, `_control_loop_age_seconds`, `_uptime_seconds`, `_total_cycles`, `_active_evses`, feeder limit/effective limit and backup configured/age/count/interval). `infra/monitoring/alerts.yml` turns them into Prometheus alerts (target down, DB down, MQTT loss, stalled loop, `> 99 A` managed load, `< 6 A` headroom, breaker exceedance, missing/stale backups), and the monitoring compose overlay mounts those rules and provisions Grafana's datasource and dashboard. Prometheus forwards firing alerts to Alertmanager (`infra/monitoring/alertmanager.yml`, `:9093`), which groups them by `alertname`/`component`, repeats critical incidents hourly, inhibits same-component warnings behind a critical alert, and delivers Slack notifications through `--config.expand-env` (`GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL`, `GRIDBALANCE_ALERT_SLACK_CHANNEL`); with no webhook configured the alerts stay visible in the Alertmanager UI.
- **Secrets:** `.env` is git-ignored and `.env.example` documents every production variable.

## 6. Modular Package Layout (`v3.46.0`)
All source modules enforce single-responsibility boundaries (`<= 485` lines per file) verified by `ruff`, `mypy`, Chromium Playwright E2E, and `tests/test_phases_89_96.py`:
- **Backend Control Core (`backend/`):** `main.py` (app + WebSocket wiring), `auth.py` (HS256 bearer RBAC), `control_core.py` (2 s loop state machine & multi-site activation), `telemetry_reporter.py` (billing, analytics, SHA-256 audit bundle, Prometheus `/metrics`), `load_balancer.py`, `forecaster.py`, `session_manager.py`, `ocpp_mapper.py`, `ocpp_ws.py` (OCPP 1.6J, 2.0.1 & ISO 15118 WS adapter), `scenario_orchestrator.py` (UCI/Kaggle + Campus 24h), `database.py` (migrations + SHA-256 chain), `mqtt_worker.py`.
- **AI Ops Agent (`backend/`):** `ai_agent.py` (perceive → reason → act loop & autonomy), `agent_rules.py` (10 ranked rules), `agent_actions.py` (guardrailed executor), `whatif_engine.py`, `agent_memory.py`, `agent_outcomes_db.py`, `agent_copilot.py`.
- **REST Routers (`backend/routers/`):** `telemetry.py` (snapshots, datasets, forecasts, billing), `system.py` (`/api/system/*`, `/api/export/*`, `/api/auth/*`, `/metrics`, `/api/sites`), `control.py` (modes, scenarios, DER, voltage), `evse.py` (`/api/evse/*`, full OCPP 1.6J + 2.0.1 suite, bulk & phase balance), `agent.py` (`/api/agent/*`: status, run, apply, autonomy, cap, what-if, ask, memory, log), `security.py` (RBAC + API key + rate limiters).
- **Physical Edge & HIL (`edge_hw/`):** `esp32_mqtt_node.py` (`1 kHz` IEC 61851-1 PWM mapper), `modbus_meter.py` (3-phase Modbus TCP FC `0x04` bridge), `esp32_cp_pwm.ino` & `platformio.ini` (ESP32 C++ LEDC PWM firmware).
- **Web Operator Console (`frontend/`):** `index.html`, `styles.css`, `app.js` (live telemetry rendering & WS), `controls.js` (operator actions, RBAC login & site switching), `audit.js` (OCPP 1.6J/2.0.1 console, clickable modal inspector, alerts, scrubber, sessions), `agent.js` (agent panel), `agent-lab.js` (what-if, copilot, memory), `agent-rules.js` / `agent-copilot.js` / `agent-demo.js` (static-demo parity), `chart.js`, `i18n.js`, `demo-state.js` & `demo-sim.js` (2 s browser closed-loop simulator + API mock).
