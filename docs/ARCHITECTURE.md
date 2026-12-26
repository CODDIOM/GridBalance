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
    DASH["4-View Navbar Dashboard (incl. AI Planner) + WebSocket"]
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

The agent is a deterministic **perceive → reason → act** loop (`off / shadow / auto`) over thirteen ranked rules (`backend/agent_rules.py`). Each insight carries severity, confidence, an evidence bundle and an optional guardrailed action (`backend/agent_actions.py`, clamped to IEC 61851-1 `6–32 A`, `<= 99 A` feeder and `20 A` BESS). Three supporting surfaces close the loop:

- **What-if sandbox (`backend/whatif_engine.py`):** deep-copies the fleet, re-runs the real phase-aware allocator for a proposed cap / BESS discharge / dispatch mode / phase rebalance, and returns `before / after / delta / per_evse` plus a feasibility verdict. The live dispatch state is never mutated; a feasible plan can then be promoted to a live fleet cap through `POST /api/agent/cap`.
- **Outcome memory (`backend/agent_memory.py`, `backend/agent_outcomes_db.py`):** every executed action persists its measured headroom, managed current and cost in the `agent_outcomes` table (migration `004_agent_outcomes`). A Beta-style shrinkage estimator blends each rule's static confidence with its measured success rate (`posterior = (successes + 4·base) / (samples + 4)`), so confident rules lose authority only as evidence accumulates.
- **NL ops copilot (`backend/agent_copilot.py`):** a bilingual (EN/TR) deterministic intent router for status, explanation, cost, safety, forecast, plan, BESS/solar, offline and per-EVSE questions, plus `cap the feeder at N A` what-if actions. The `plan` intent ("When should the EVs charge overnight?") runs the same 48-slot cost-aware planner as `/api/ai/plan` and answers with planned vs immediate cost and feasibility. The same router runs in the browser (`frontend/agent-copilot.js`) for static GitHub Pages parity; optional LLM polishing never blocks the deterministic answer.
- **Look-ahead rules (`R11`, `R12`):** the agent's context now carries a compact form of the predictive schedule (`backend/ai_agent.py::_plan_summary`). `R11-plan-infeasible` raises a warning with a one-click SoC-Priority action when the 24 h plan cannot reach every target SoC, and `R12-plan-savings` reports the `>= 10%` saving available by waiting for a cheaper window. Both are advisory evidence, not new actuators, so the safety envelope is unchanged.

REST surface: `GET /api/agent/status`, `POST /api/agent/run|apply|autonomy|cap|whatif|ask|dismiss`, `GET|DELETE /api/agent/memory|log`.

The panel is chat-first (`v3.57.0`): `frontend/agent.js` renders each recommendation as a bubble in `#agent-insight-list` with confidence, evidence and its **Apply** / **Dismiss** buttons, and `frontend/agent-lab.js` appends each question and answer as a chat turn in `#agent-copilot-answer` (last eight turns, auto-scrolled). The header holds the only autonomy switch — **Off / Shadow / Autopilot** — and everything expert-level (what-if sandbox, fleet-cap and confidence badges, run/release, outcome memory, decision log) lives in one collapsed **Advanced** drawer. A duplicate summary line is kept only as a screen-reader live region.

**Autopilot safety:** `AIOpsAgent._auto_execute()` skips an action whose fingerprint was applied within `AUTO_REPEAT_COOLDOWN_S` (300 s), so the 10 s reasoning pass cannot re-apply the same cap and flood the outcome memory. Every action still passes `agent_actions` bounds (`6–32 A` per EVSE, `<= 99 A` feeder).

**Autonomy persistence:** `POST /api/agent/autonomy` writes the chosen mode into `agent_settings` (`backend/agent_settings_db.py`), and `ControlCoreState.__init__` restores it before the first control cycle. `GRIDBALANCE_AGENT_MODE` therefore only decides the starting mode of a fresh database.

---

## 4b. AI Planner — ML Base-Load Forecast & Predictive Charging Plan (`v3.55.0`)

The planner answers a different question than the agent: not “what is wrong now?” but “given the next 24 hours, when should each vehicle charge?”. It is advisory — the 2 s balancer keeps final authority over the PWM duty cycle.

- **Forecast (`backend/ml_forecaster.py`):** a ridge regression over 24 h Fourier features (3 harmonics, `λ = 0.5`) predicts the site base load, then a decaying live-offset correction (`τ = 3 h`) blends the model with the last MQTT meter reading, so a real-time surge is honoured while the shape of the day comes from the trained curve. Weights live in `data/ml_baseload_model.json` (produced by `scripts/train_baseload_model.py`) and the model card exposes the training/validation report. Leave-one-dataset-out validation over the campus, UCI/Kaggle and smart-home datasets gives a hybrid MAE of `10.94 A` versus `16.70 A` for pure persistence at a 12 h horizon.
- **Plan (`backend/smart_planner.py`):** 48 half-hour slots. For every vehicle the remaining energy (`need_kwh` from SoC, target SoC and battery capacity) is placed greedily into the cheapest EPDK ToU slots, subject to the per-EVSE IEC 61851-1 `6–32 A` window, the forecast headroom (`effective feeder limit − 1 A margin − net base load`, PV subtracted) and the departure window. The response reports `planned_cost_tl` vs `asap_cost_tl`, per-vehicle `finish_min` / `feasible` / `shortfall_kwh`, and `summary.peak_planned_total_a`, so an infeasible case is visible instead of silently oversubscribing the feeder.
- **REST surface:** `GET /api/ai/model` (model card without weights), `GET /api/ai/forecast` (base-load curve), `GET /api/ai/plan` (`window = asis | overnight | <hours>` what-if for vehicles that stay parked). All three are read-only and listed in `GET /api/system/endpoints`.
- **UI (`frontend/ai-view.js`, `ai-planner.js`, `ai-model.js`, `ai-planner.css`):** the **AI Planner** tab injects itself into the navbar, renders the 24 h plan chart (stacked per-EVSE amps + forecast net load, headroom and tariff on the right axis), the per-vehicle table and the model card, and runs the same math in the browser for GitHub Pages (`demo-sim.js` parity).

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
- **Metrics & alerting (`backend/telemetry_reporter.py`, `infra/monitoring/`):** `/metrics` exports the business KPIs plus operational gauges (`gridbalance_up`, `_database_up`, `_mqtt_connected`, `_control_loop_age_seconds`, `_uptime_seconds`, `_total_cycles`, `_active_evses`, feeder limit/effective limit and backup configured/age/count/interval) and the AI Planner gauges (`_ai_plan_evs_planned`, `_ai_plan_cost_tl{plan="smart|asap"}`, `_ai_plan_savings_tl|_pct`, `_ai_plan_peak_planned_a`, `_ai_plan_feasible`, `_ai_plan_shortfall_kwh`, `_ai_model_mae_a{predictor="hybrid|persistence"}`). `infra/monitoring/alerts.yml` turns them into Prometheus alerts (target down, DB down, MQTT loss, stalled loop, `> 99 A` managed load, `< 6 A` headroom, breaker exceedance, missing/stale backups, infeasible/over-cap predictive plans and a model worse than persistence), and the monitoring compose overlay mounts those rules and provisions Grafana's datasource and dashboard. Prometheus forwards firing alerts to Alertmanager (`infra/monitoring/alertmanager.yml`, `:9093`), which groups them by `alertname`/`component`, repeats critical incidents hourly, inhibits same-component warnings behind a critical alert, and delivers Slack notifications through `infra/monitoring/alertmanager-entrypoint.sh`, which renders `GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL` / `GRIDBALANCE_ALERT_SLACK_CHANNEL` into the mounted template at container start (and removes the Slack receiver when no webhook is set); with no webhook configured the alerts stay visible in the Alertmanager UI.
- **Secrets:** `.env` is git-ignored and `.env.example` documents every production variable.
- **Offsite backups (`v3.50.0`, `backend/backup.py`):** when `GRIDBALANCE_BACKUP_S3_BUCKET` is set, every retained archive is mirrored to an S3-compatible store; admins can push on demand with `POST /api/system/backup/offsite` (aliases `/s3`, `/sync`) or upload the newest archive with `POST /api/system/backup/upload`.
- **Integrity checksums (`v3.54.0`):** each scheduled, on-demand and offsite archive records a SHA-256 digest (`backup_checksum` / `verify_backup_checksum`); restores verify it before touching the live database.
- **Leader election (`v3.51.0`, `backend/leader_election.py`, `backend/leader_store.py`):** replicas compete for a shared-database lease (single-host `flock` fallback) so exactly one process owns the 2 s loop, MQTT client and scheduled tasks; followers serve the read-only API and report state through `GET /api/leader`. `backend/main.py` acquires on startup and releases on shutdown.
- **Restore drill (`v3.52.0`, `backend/backup.py`, `scripts/restore_db.py`):** `restore_sqlite_backup` / `restore_postgres_backup` rebuild a database from a verified archive, either from the CLI or through admin-only `POST /api/system/restore`.
- **Migration rollback (`v3.53.0`, `backend/migration_store.py`):** admin-only `POST /api/schema/rollback` reverts tracked migrations to a target version (`rollback_to_version`, `migrate_down`, `reset_migrations`).
- **CI/CD (`.github/workflows/`):** `ci.yml` runs lint/type-check/tests plus a Docker build & production smoke job and the monitoring overlay check; `dependency-review.yml` blocks vulnerable dependency changes; `release.yml` publishes tagged releases; `pages.yml` deploys the static demo.

## 6. Modular Package Layout (`v3.46.0`)
All source modules enforce single-responsibility boundaries (`<= 500` lines per file) verified by `ruff`, `mypy`, Chromium Playwright E2E, and `tests/test_phases_89_96.py`:
- **Backend Control Core (`backend/`):** `main.py` (app + WebSocket wiring), `auth.py` (HS256 bearer RBAC), `control_core.py` (2 s loop state machine & multi-site activation), `telemetry_reporter.py` (billing, analytics, SHA-256 audit bundle, Prometheus `/metrics`), `load_balancer.py`, `forecaster.py`, `session_manager.py`, `ocpp_mapper.py`, `ocpp_ws.py` (OCPP 1.6J, 2.0.1 & ISO 15118 WS adapter), `ocpp_security.py` (Security Profile 2: CSR validation, signed certificates, frame signatures & replay guard), `ocpp_smart_charging.py` (OCPP 2.0.1 smart-charging profile store, stack/composite schedule evaluation & 0 A / 6–32 A validation), `ocpp_auth.py` (OCPP 2.0.1 Local Authorization List: monotonic versions, token statuses/expiry, offline auth cache), `ocpp_reservation.py` (OCPP 2.0.1 connector reservations: ReserveNow / CancelReservation / ReservationStatusUpdate, lazy expiry, token matching), `ocpp_firmware.py` (OCPP 2.0.1 signed firmware updates: manifest HMAC/SHA-256 validation, anti-rollback, status lifecycle & per-EVSE version history), `ocpp_certificates.py` (OCPP 2.0.1 certificate lifecycle: InstallCertificate / DeleteCertificate / GetInstalledCertificateIds / CertificateSigned, SHA-256 hash table, chain & capacity bounds), `ocpp_monitoring.py` (OCPP 2.0.1 variable monitoring: SetVariableMonitoring / ClearVariableMonitoring / GetMonitoringReport, threshold/delta/periodic evaluation with alert cooldown), `ocpp_transactions.py` (OCPP 2.0.1 remote transaction control: RequestStartTransaction / RequestStopTransaction with local-auth/reservation guards, monotonic transaction IDs, bounded history & TransactionEvent sync), `ocpp_display.py` (OCPP 2.0.1 display messages: SetDisplayMessage / GetDisplayMessages / ClearDisplayMessage with priority/state/format validation, ISO validity windows, lazy expiry purge & 12-message per-EVSE cap), `ocpp_logs.py` (OCPP 2.0.1 log collection: GetLog / LogStatusNotification with URL/bounds validation, single-active job cancellation, bounded 20-job history & strict status transitions), `ocpp_security_events.py` (OCPP 2.0.1 SecurityEventNotification validation, critical/warning classification, timestamp age windows & bounded 50-event per-EVSE history), `ocpp_variables.py` (OCPP 2.0.1 GetVariables / SetVariables / NotifyReport: typed variable registry, IEC 6-32 A bounds, read-only rejection, bounded overrides & 5-report history), `ocpp_events.py` (OCPP 2.0.1 NotifyEvent: 30-day timestamp windows, 1–32 event entries, component/variable/tag validation, bounded 100-event per-EVSE history & device-model summary), `ocpp_availability.py` (OCPP 2.0.1 ChangeAvailability: 0–16 connector bounds, Operative/Inoperative state, live EVSE enforcement, bounded 50-entry history & device-model summary), `ocpp_network.py` (OCPP 2.0.1 SetNetworkProfile: slots 1–32, whitelisted version/interface/transport, credential-free ws(s) URL validation, secret-redacted auth/VPN storage, 16-profile cap, bounded 50-update history & device-model summary), `ocpp_unlock.py` (OCPP 2.0.1 UnlockConnector: connector 0–16 validation, transaction-aware OngoingAuthorizedTransaction guard, UnknownConnector handling, bounded 50-attempt history & device-model summary), `ocpp_data_transfer.py` (OCPP 2.0.1 DataTransfer: vendor/message/data schema validation, GridBalance Ping/GetStatus/V2GDispatch (6–16 A V2G bounds), UnknownVendorId/UnknownMessageId/Rejected statuses, bounded 50-transfer history & device-model summary), `scale_harness.py` (hardware-free 100/500/1000-EVSE scale & fault-injection harness), `scenario_orchestrator.py` (UCI/Kaggle + Campus 24h), `database.py` (migrations + SHA-256 chain), `db_lock.py` (serialized SQLite access), `sim_actions.py` (local simulator action mirror), `mqtt_worker.py`, `audit_store.py`, `settings.py`, `backup.py`, `logging_config.py`, `leader_election.py` + `leader_store.py` (shared-database leader lease, with `leader.py`, `leader_lock.py`, `leadership.py` and `election.py` as re-export shims).
- **AI Ops Agent (`backend/`):** `ai_agent.py` (perceive → reason → act loop & autonomy), `agent_rules.py` + `agent_rule_utils.py` (13 ranked rules incl. the planner look-ahead), `agent_actions.py` (guardrailed executor), `whatif_engine.py`, `agent_memory.py`, `agent_outcomes_db.py`, `agent_settings_db.py`, `agent_copilot.py` + `agent_copilot_tr.py` + `agent_intent.py`, `agent_narration.py`, `agent_v2g.py`.
- **AI Planner (`backend/`):** `ml_forecaster.py` (Fourier ridge + live-offset correction, model card from `data/ml_baseload_model.json`), `smart_planner.py` (48-slot cost-aware schedule with IEC/feeder constraints), `backend/routers/ai.py` (`/api/ai/model|forecast|plan`); retraining lives in `scripts/train_baseload_model.py`.
- **REST Routers (`backend/routers/`):** `telemetry.py` (snapshots, datasets, forecasts, billing), `system.py` (`/api/system/*`, `/api/export/*`, `/metrics`, `/api/sites`), `control.py` (modes, scenarios, DER, voltage), `evse.py` (`/api/evse/*`, full OCPP 1.6J + 2.0.1 suite, bulk & phase balance), `agent.py` (`/api/agent/*`: status, run, apply, autonomy, cap, what-if, ask, memory, log), `ai.py` (`/api/ai/*`: model card, forecast, plan), `sites_auth.py` (`/api/auth/*`, site activation), `leader.py` (`/api/leader`), `restore.py` (`/api/system/restore`), `migrations.py` (`/api/schema/rollback`), `security.py` (RBAC + API key + rate limiters).
- **Physical Edge & HIL (`edge_hw/`):** `esp32_mqtt_node.py` (`1 kHz` IEC 61851-1 PWM mapper), `modbus_meter.py` (3-phase Modbus TCP FC `0x04` bridge), `esp32_cp_pwm.ino` & `platformio.ini` (ESP32 C++ LEDC PWM firmware).
- **Shared Library (`shared/`):** `config.py` (`APP_VERSION`, `GRID_CONFIG`, site limits, ToU pricing, topic helpers, battery taper), `models.py` (EVSE, telemetry and allocation dataclasses), `mqtt_config.py` (optional MQTT v5 username/password and TLS 1.3 CA).
- **Virtual Edge Simulators (`simulators/`):** `evse_agent.py` (virtual EVSE with 6 s watchdog), `meter_agent.py` (3-phase feeder meter), `runner.py` (simulator entrypoint).
- **Web Operator Console (`frontend/`):** `index.html`, `styles.css`, `app.js` (live telemetry rendering & WS), `controls.js` (operator actions, RBAC login & site switching), `audit.js` (OCPP 1.6J/2.0.1 console, clickable modal inspector, alerts, scrubber, sessions), `evse-cards.js` (in-place EVSE card renderer), `agent.js` (agent panel), `agent-lab.js` (what-if, copilot, memory), `agent-fab.js` (floating copilot), `ai-view.js` / `ai-planner.js` / `ai-model.js` (AI Planner tab, 24 h plan chart & model card) with `ai-planner.css`, `agent-rules.js` / `agent-copilot.js` / `agent-demo.js` (static-demo parity), `alert-tr.js` / `agent-tr.js` / `i18n.js` / `i18n-extra.js` (EN/TR translations), `chart.js`, `digital-twin.js` (3D substation twin), `fleet-compare.js` (A/B compare), `pwm-scope.js` (PWM oscilloscope), `jury-tour.js`, `tutorial.js`, `demo-state.js` & `demo-sim.js` (2 s browser closed-loop simulator + API mock).
