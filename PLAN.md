# GridBalance-IoT Development Plan (`PLAN.md`)

> **Repo:** `https://github.com/CODDIOM/GridBalance`  
> **Course:** COM473 – Internet of Things and Industry 4.0  
> **Task Board:** Tracked in **GitHub Issues** (assigned to `BerattCelikk`, `Umutodabass`, `yarenn-code`)  
> **CI/CD:** Automated via `.github/workflows/ci.yml` on every push & PR  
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

## Phase 2 — Security Hardening (TLS 1.3 + ACL) & Automated E2E Stress Tests ✅ (Completed)
- [x] **MQTT TLS 1.3 & Per-Device Auth:** Added `infra/mosquitto/mosquitto-tls.conf`, `mosquitto_passwd` generation in `gen_certs.sh`, and shared `configure_mqtt_security` helper in `shared/mqtt_config.py`.
- [x] **Automated E2E Integration Tests (`tests/test_stress_simulation.py`):** Spins up real Mosquitto v5 + FastAPI Control Core + Virtual Edge simulators and asserts all 4 KPIs (`0%` exceedance, `< 2.0 s` latency, `> 90%` night utilization, `< 6.0 s` LWT recovery).
- [x] **GitHub Actions CI (`.github/workflows/ci.yml`):** Automatically installs Mosquitto + `uv` and runs `uv run pytest -v` on every push/PR.

---

## Phase 3 — Docker Stack & Report Export ✅ (Completed)
- [x] **Docker Compose (`Dockerfile`, `docker-compose.yml`):** Containerized Mosquitto v5, TimescaleDB (PostgreSQL), FastAPI Control Core, and Virtual Edge Simulators.
- [x] **Telemetry & KPI Export:** Added `GET /api/export/csv` and the **Export CSV** button on the Web Operator Console.

---

## Phase 4 — Final Demo Polish & Documentation ✅ (Completed)
- [x] **OCPP 1.6 JSON Inspector:** Added `GET /api/evse/{evse_id}/ocpp` and an **OCPP 1.6** modal on each EVSE card to inspect live `SetChargingProfile` payloads.
- [x] **Final Documentation:** Updated `README.md` with architecture, Docker/TLS instructions, KPI targets, and team roles.
