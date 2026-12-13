# GridBalance-IoT — COM473 Capstone Presentation Deck (11 Slides)

## Slide 1 — Title & Team
- **Title:** GridBalance-IoT: Smart EV Charging Load Balancing System
- **Course:** COM473 — Internet of Things and Industry 4.0 (Istanbul Aydın University)
- **Team:** Berat Erol Çelik (Group Leader / Architecture & Engine), Umut Odabaş (Simulators / MQTT / OCPP), Elif Yaren Evin (Web Console / Telemetry UI)

## Slide 2 — Problem Statement
- Unmanaged EV charging (`3 × 32 A = 96 A`) + building daytime base load (`45 A`) = **`141 A`**, tripping a **`100 A`** main breaker.
- Upgrading building transformers costs tens of thousands of dollars; software-defined dynamic load balancing solves this in real time.

## Slide 3 — System Objectives & KPIs
- **0%** feeder exceedance ($\le 99.0\text{ A}$ on a $100\text{ A}$ breaker)
- **< 2.0 s** throttle dispatch latency
- **> 90%** off-peak spare capacity utilization
- **< 6.0 s** offline charger LWT fail-safe recovery

## Slide 4 — 4-Tier IoT Architecture
- **Tier 1 (Edge):** Virtual & Physical (`edge_hw/`) EVSEs (IEC 61851-1 `6 A–32 A`) + 400 V 3-Phase Feeder Meter.
- **Tier 2 (Broker):** Mosquitto MQTT v5 with QoS 1, TLS 1.3, Per-Device ACL, and LWT.
- **Tier 3 (Control Core):** FastAPI 2 s closed-loop engine, OCPP 1.6J mapper & WS adapter, SQLite/TimescaleDB.
- **Tier 4 (Operator Console):** 4-view Navbar Dashboard (`Overview`, `Chargers & Control`, `AI Planner`, `Audit & Sessions`).

## Slide 5 — Dynamic Load-Balancing & Phase-Aware Math
- $I_{\text{avail}} = \max(0, I_{\text{eff}}(T_{\text{tx}}) - I_{\text{net\_base}} - 1.0\text{ A})$.
- Enforces per-phase (`L1 / L2 / L3`) limits, IEC 61851-1 `6 A` floor (pauses highest-SoC vehicle), and departure-time urgency weighting.

## Slide 6 — DER Integration (Solar PV, BESS & V2G)
- Net base load offset via rooftop Solar PV, stationary BESS, and bidirectional **V2G** EV discharge.
- Immediate rebalance on DER drop prevents transient breaker spikes.

## Slide 6b — AI Ops Agent (`v3.46.0`)
- Explainable **perceive → reason → act** agent fusing forecast, thermal drift, voltage envelope, phase imbalance, SoC fleet and EPDK tariff into ranked, confidence-scored recommendations.
- `off / shadow / auto` autonomy with guardrailed actions (fleet cap, BESS peak-shaving, phase rebalance, mode switch, OCPP reset) hard-clamped to IEC `6–32 A` and `<= 99 A`, plus a full decision audit log.
- **Chat panel (`v3.57.0`):** the console shows the agent as a conversation — recommendations arrive as bubbles with confidence, evidence and **Apply** / **Dismiss**, and typed questions become bubbles with answers; one header switch sets **Off / Shadow / Autopilot**, and the what-if sandbox, outcome memory and decision log sit in one collapsed **Advanced** drawer.
- **Autopilot:** in this mode the agent applies its own safe actions at most once per five minutes per action fingerprint, so it never repeats the same fleet cap every cycle; the IEC `6–32 A` and `≤ 99 A` limits are enforced by the executor in every mode.
- **Learning:** the outcome memory shrinks rule confidence toward measured success, a dismissal counts as a failed observation, and `/metrics` plus Grafana panels 13–14 expose rule quality and near misses. The bilingual ops copilot and the whole panel are mirrored in the static demo.

## Slide 6c — AI Planner: ML Forecast & Predictive Schedule (`v3.55.0`)
- Ridge regression over 24 h Fourier features with a decaying live-offset correction predicts the site base load; hybrid MAE `10.94 A` vs `16.70 A` persistence at a 12 h horizon (leave-one-dataset-out over three real datasets).
- A 48-slot planner moves each vehicle's remaining kWh into the cheapest EPDK ToU windows while respecting IEC `6–32 A`, the `<= 99 A` feeder cap and departure times — one EV overnight: `66.6 TL` instead of `176.4 TL` (`62.2%` saving).
- Advisory by design: the 2 s balancer keeps final authority, and the same `/api/ai/plan` math runs in the static demo tab.
- The AI Ops Agent consumes the plan: `R11` warns when the schedule cannot meet a departure and offers SoC-Priority, `R12` quantifies the `>= 10%` saving from waiting; the copilot answers "when should the EVs charge overnight?" through the same planner.
- `/metrics` exposes the plan (cost, savings, peak, feasibility, shortfall) and the model's honest MAE, feeding three new Prometheus alerts and Grafana panels; retraining is reproducible and hash-checked against the committed artefact.

## Slide 7 — Industrial Protocols: MQTT v5 & OCPP 1.6J / 2.0.1
- Per-device ACLs prevent current-limit spoofing; LWT releases `32 A` reservations in `< 0.5 s`.
- OCPP 1.6J (`SetChargingProfile`, `RemoteStartTransaction`, `RemoteStopTransaction`) & OCPP 2.0.1 (`SecurityEventNotification`, `TransactionEvent`, `GetVariables`) via live WS Charge Point adapter.

## Slide 8 — Live Demo & 60-Second Stress Test
- Walkthrough: `Daytime Peak (141 A -> 99 A)` $\rightarrow$ `HVAC Surge (156 A -> 99 A)` $\rightarrow$ `LWT Drop` $\rightarrow$ `60s Stress Test`.

## Slide 9 — Benchmark & Test Results
- `0.0%` breaker exceedance, `< 1 ms` computation latency, `100.0%` off-peak utilization, automated pytest & GitHub Actions CI.

## Slide 10 — Conclusion & Live Access
- Ready for deployment via `docker compose up --build` or `uv run python scripts/run_demo.py`, with Prometheus `/metrics` & Grafana support.
- **Live Interactive Demo (Zero-Install):** `https://coddiom.github.io/GridBalance/`
- **Observability & alerting (`v3.48.0` → `v3.49.0`):** production `/metrics` gauges for database/MQTT/control-loop/backup health, Prometheus alert rules for outages, loop stalls, the `99 A` ceiling and stale backups, Alertmanager severity routing with Slack delivery (critical repeats hourly, critical inhibits same-component warnings), and a provisioned Grafana datasource + dashboard in the monitoring overlay; **209** automated tests.
- **Production hardening (`v3.47.0`):** scheduled, gzip-compressed backups with retention (`GRIDBALANCE_BACKUP_DIR`) plus admin `POST /api/system/backup` and `GET /api/system/backups`, hardened response headers (nosniff / frame-deny / referrer / permissions, HSTS in production) and authenticated `/metrics`; **186** automated tests. fail-closed production auth for reads, writes and WebSocket/OCPP streams (no RBAC keys ⇒ startup refuses), required `GRIDBALANCE_JWT_SECRET`, explicit CORS origins, `GET /api/health/ready` DB/MQTT probe, database-backed rate limits shared across workers, hourly history retention, a single-controller deployment guard, control-loop freshness in readiness, DB fail-fast instead of silent SQLite fallback, production docs opt-in, request IDs + JSON access logs, verified SQLite/PostgreSQL backups, non-root Docker image with `HEALTHCHECK`, and `180` automated tests.
- **GitHub Repository & Live Demo (`v3.55.0`):** `https://github.com/CODDIOM/GridBalance` · `https://coddiom.github.io/GridBalance/` (209 automated tests, up from the 135+ milestone, Green CI)
- **Production & Hardware Readiness (`v3.34.0`):** HS256 RBAC (`viewer` / `operator` / `admin`), SHA-256 audit hash-chaining, multi-site activation (`/api/sites/{id}/activate`), Modbus TCP meter bridge, ESP32 `1 kHz` PWM firmware (`esp32_cp_pwm.ino`), and ISO 15118 Plug & Charge (`149` passing tests).
