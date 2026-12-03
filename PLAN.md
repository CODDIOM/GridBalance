# GridBalance-IoT Development Plan (`PLAN.md`)

> **Repo:** `https://github.com/CODDIOM/GridBalance`  
> **Course:** COM473 – Internet of Things and Industry 4.0  
> **Rule:** Every completed prompt/step is automatically committed and pushed to `origin master` (see `AGENTS.md`).

---

## Phase 1 — Core 4-Tier Simulation & Web Console ✅ (Completed)
- [x] Shared electrical & MQTT topic configuration (`100 A` feeder, `400 V` 3-phase, `6 A–32 A`, `2 s` loop, `6 s` heartbeat).
- [x] Dynamic Load Balancer (`Equal` & `SoC-Priority`, `I_avail = I_max - I_base - I_margin`, `6 A` IEC floor pause).
- [x] OCPP 1.6 `SetChargingProfile` mapper & SQLite audit/telemetry logger.
- [x] Mosquitto v5 broker setup (`mosquitto.conf`, `acl.conf`, `gen_certs.sh`).
- [x] Virtual Edge simulators (`EVSE #1–#4` with MQTT v5 LWT + `6 A` local fallback, `Feeder Meter`).
- [x] WebSocket-driven Web Operator Console with Chart.js comparison (`GridBalance-IoT` vs `Unmanaged`), KPI cards, and `60s Stress Test` trigger.
- [x] Unit tests (`tests/test_load_balancer.py` — 7/7 passing).

---

## Phase 2 — Security Hardening (TLS 1.3 + ACL) & Automated E2E Stress Tests (Next)
- [ ] **MQTT TLS 1.3 & Per-Device Auth:** Add username/password generation (`mosquitto_passwd`) and TLS 1.3 listener (`8883`) support across `backend/mqtt_worker.py` and `simulators/`.
- [ ] **Automated E2E Integration Tests (`tests/test_stress_simulation.py`):**
  - Spin up Mosquitto + FastAPI + Simulators in test mode.
  - Assert all 4 proposal KPIs automatically:
    - `0%` feeder exceedance ($\le 99\text{ A}$)
    - `< 2.0 s` throttle response latency
    - `> 90%` off-peak spare capacity utilization
    - `< 6.0 s` offline LWT recovery

---

## Phase 3 — TimescaleDB / Docker Stack & Report Export
- [ ] **Docker Compose (`docker-compose.yml`):** Containerize Mosquitto v5, TimescaleDB (PostgreSQL), FastAPI Control Core, and Simulators for one-command reproducible deployment.
- [ ] **Telemetry & KPI Export:** Add `/api/export/csv` and a "Download Report CSV" button on the Web UI so the team can export real simulation graphs/tables directly for the COM473 final report.

---

## Phase 4 — Final Demo Polish & Documentation
- [ ] **UI & Demo Polish:** Add OCPP 1.6 JSON inspector modal on EVSE cards so the instructor can view live `SetChargingProfile` payloads in real time.
- [ ] **Final Documentation:** Complete `README.md` with architecture diagram, KPI benchmark results table, and team contribution breakdown.
