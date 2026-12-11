# GridBalance-IoT — COM473 Capstone Final Report Summary

**Institution:** Istanbul Aydın University — Department of Computer Engineering  
**Course:** COM473 — Internet of Things and Industry 4.0  
**Team:** Berat Erol Çelik (`@BerattCelikk`), Umut Odabaş (`@Umutodabass`), Elif Yaren Evin (`@yarenn-code`)

---

## 1. Executive Summary
**GridBalance-IoT** prevents main-breaker overloads when multiple EVs charge simultaneously behind a constrained building feeder (`100 A`, `400 V` 3-phase). Using a **2-second closed-loop** over **MQTT v5** and **OCPP 1.6J**, the FastAPI Control Core dynamically throttles EVSEs within IEC 61851-1 Mode 3 bounds (`6 A–32 A`), achieving **0.0% breaker exceedance** ($\le 99.0\text{ A}$) while maximizing off-peak spare capacity utilization (**100.0%**).

---

## 2. Key Technical Contributions
1. **4-Tier IoT Architecture:** Virtual & Physical Edge (`simulators/`, `edge_hw/`) $\leftrightarrow$ Mosquitto MQTT v5 (QoS 1, TLS 1.3, Per-Device ACL, LWT) $\leftrightarrow$ FastAPI Control Core (`backend/`) $\leftrightarrow$ 3-View Web Operator Console (`frontend/`).
2. **Phase-Aware Water-Filling Engine:** Protects `L1 / L2 / L3` independently, honors the `6 A` IEC 61851-1 floor (pausing highest-SoC EVs), and supports `Equal`, `SoC-Priority` (with departure-time urgency), and **Transformer Thermal Derating** ($> 65^\circ\text{C}$).
3. **DER & Bidirectional V2G Integration:** Supports Solar PV offset, Stationary BESS discharge, and **V2G** vehicle discharge (`<= 16 A`) with immediate rebalance on DER drops.
4. **Predictive & Financial Layer:** Rolling `LoadForecaster` (`+5m` / `+15m` congestion risk), Time-of-Use (ToU) + dynamic **Spot Tariff** engine, and SQLite/TimescaleDB session audit.
5. **Industrial Observability & Security:** OCPP 1.6J (`SetChargingProfile`, `RemoteStartTransaction`, `RemoteStopTransaction`, WS `/ocpp/{evse_id}`), Prometheus `/metrics` + Grafana, optional `X-API-Key` guard, and CSV / Audit JSON exports.
6. **AI Ops Agent (`v3.46.0`):** Deterministic, explainable perceive → reason → act loop (`backend/ai_agent.py`, `agent_rules.py`, `agent_actions.py`) over 10 ranked rules with confidence scores, evidence bundles and `off / shadow / auto` autonomy. Every action passes a guardrailed executor clamped to IEC 61851-1 `6–32 A` and `<= 99 A`, is written to a decision audit log, and optionally narrated by an OpenAI-compatible LLM (`GRIDBALANCE_LLM_BASE_URL`); the Web UI and GitHub Pages demo mirror the same rule engine. **Agent Lab (`v3.46.0`)** adds a read-only what-if sandbox (`/api/agent/whatif`), an outcome-memory table (`004_agent_outcomes`) that self-calibrates confidence toward measured success, and a deterministic bilingual NL copilot (`/api/agent/ask`).

---

## 3. Validation & Test Results
- **Automated Test Suite (`GRIDBALANCE_BROWSER_E2E=1 uv run pytest -v`):** **145+ unit, API, OCPP 1.6J & 2.0.1 WS/REST, SHA-256 audit integrity, MQTT ACL security, UI/demo parity, Chromium Playwright E2E, and live Mosquitto stress tests** pass with **0 skipped**.
- **v2.4.0 Additions:** Kaggle smart-meter CSV auto-converter, grid voltage sag/swell & thermal drift derating, Auto-BESS, 3-phase auto-balance, OCPP 1.6J live console, EV fleet presets, `CO₂` avoided & 30-day savings projection, and 100% GitHub Pages parity (`demo-sim.js`).
- **v3.32.0 Milestones:** Full OCPP 2.0.1 REST & WebSocket suite (`BootNotification`, `Heartbeat`, `SecurityEventNotification`, `TransactionEvent`, `GetVariables`, `SetVariables`, `NotifyReport`, Device Model JSON inspector), multi-EVSE console selector & quick-switch, UCI/Kaggle 24h replay, EPDK 3-Time ToU scrubber + auto-play, SHA-256 audit hash-chain badge, and pure Light-Theme responsive console verified at 1080p and 390px.
- **Reference Docs:** [`ARCHITECTURE.md`](./ARCHITECTURE.md), [`BENCHMARK_REPORT.md`](./BENCHMARK_REPORT.md), [`DEMO_GUIDE.md`](./DEMO_GUIDE.md), [`SLIDES.md`](./SLIDES.md).
- **v3.34.0 Production Verification:** **149** automated tests passing (including 100-EVSE scale SLA `< 50 ms`, SHA-256 audit tamper detection, HS256 RBAC, ISO 15118 OCPP 2.0.1 handlers, ESP32 C++ syntax validation, and headless Playwright E2E).
- **v3.44.0 AI Ops Agent:** **156** automated tests passing, including congestion look-ahead autonomy, electrical-envelope guardrail clamping (`6–32 A` / `<= 99 A`), agent REST surface (`status` / `run` / `apply` / `autonomy` / `cap` / `log`), and static-demo rule-engine parity.
- **v3.49.0 Alert delivery:** **192** automated tests passing (1 environment-dependent skip), adding operational `/metrics` gauges (database, MQTT, control-loop age, uptime, cycles, feeder limits, backup age/count) and Prometheus alert rules for outages, stalled loops, the `99 A` managed-load ceiling, low headroom, breaker exceedance and missing/stale backups, plus Grafana datasource/dashboard provisioning and alert-rule wiring in `docker-compose.monitoring.yml`; `v3.49.0` adds Alertmanager severity routing (`infra/monitoring/alertmanager.yml`), env-expanded Slack delivery, critical-inhibits-warning rules and the `:9093` service in the monitoring overlay.
- **v3.47.0 Operations:** **186** automated tests passing (1 environment-dependent skip), adding scheduled gzip backups with retention (`GRIDBALANCE_BACKUP_DIR`, `INTERVAL_HOURS`, `KEEP`), admin `POST /api/system/backup` / `GET /api/system/backups`, hardened response headers (nosniff, frame-deny, referrer, permissions, production HSTS) and authentication for the Prometheus `/metrics` endpoint in production.
- **v3.46.0 Production hardening:** **180** automated tests passing (1 environment-dependent skip), adding fail-closed production auth for reads, writes, WebSocket and OCPP streams, startup validation for RBAC/JWT/CORS, `GET /api/health/ready`, database-backed rate limits shared across workers, hourly history retention with a single-controller deployment guard, control-loop freshness and DB fail-fast in readiness, production docs opt-in, request IDs and JSON access logs, verified SQLite/PostgreSQL backup tooling, a single `APP_VERSION` source, a non-root container with `HEALTHCHECK`, and `.env` secret hygiene.
- **v3.45.0 Agent Lab:** **164** automated tests passing (1 environment-dependent skip), adding read-only what-if simulation, outcome-memory confidence calibration, the bilingual NL copilot, migration `004_agent_outcomes`, and full static-demo parity for all three surfaces.
