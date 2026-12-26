# GridBalance-IoT 10-Phase Development Plan (`PLAN.md`)

> **Repo:** `https://github.com/CODDIOM/GridBalance`  
> **Course:** COM473 – Internet of Things and Industry 4.0  
> **Task Board:** Tracked in **GitHub Issues** (`BerattCelikk`, `Umutodabass`, `yarenn-code`)  
> **CI/CD:** Automated via `.github/workflows/ci.yml` on every push & PR  
> **Rule:** Every completed prompt/step is automatically committed and pushed to `origin master` (see `AGENTS.md`).

---

## Phase 1 — Core 4-Tier Simulation & Web Console ✅
- [x] Shared electrical & MQTT topic configuration (`100 A` feeder, `400 V` 3-phase, `6 A–32 A`, `2 s` loop, `6 s` heartbeat).
- [x] Dynamic Load Balancer (`Equal` & `SoC-Priority`, `I_avail = I_max - I_base - I_margin`, `6 A` IEC floor pause).
- [x] OCPP 1.6 `SetChargingProfile` mapper & SQLite audit/telemetry logger.
- [x] Virtual Edge simulators (`EVSE #1–#4` with MQTT v5 LWT + `6 A` local fallback, `Feeder Meter`).
- [x] WebSocket-driven Web Operator Console with Chart.js comparison & `60s Stress Test` trigger.

## Phase 2 — Security Hardening (TLS 1.3 + ACL) & E2E MQTT Tests ✅
- [x] `infra/mosquitto/mosquitto-tls.conf`, `gen_certs.sh` (`mosquitto_passwd`), and `shared/mqtt_config.py`.
- [x] `tests/test_stress_simulation.py`: E2E Mosquitto v5 test verifying `0%` exceedance, `< 2.0 s` latency, `> 90%` utilization, `< 6.0 s` LWT recovery.
- [x] `.github/workflows/ci.yml`: Automated GitHub Actions CI.

## Phase 3 — Docker Stack & CSV Telemetry Export ✅
- [x] `Dockerfile` & `docker-compose.yml` (Mosquitto v5 + TimescaleDB + FastAPI + Simulators).
- [x] `GET /api/export/csv` & Web UI **Export CSV** button.

## Phase 4 — Live OCPP 1.6 JSON Inspector & Documentation ✅
- [x] `GET /api/evse/{evse_id}/ocpp` & Web UI **OCPP 1.6** modal.
- [x] Updated `README.md` with architecture, team roles, Docker, and TLS 1.3 instructions.

## Phase 5 — COM473 Benchmark Report & Stress-Test CSV ✅
- [x] `scripts/generate_report.py` generating `docs/BENCHMARK_REPORT.md` and `docs/stress_test_report.csv`.

## Phase 6 — Green CI/CD (AppArmor Fix) & Time-of-Use (ToU) Tariff Engine ✅
- [x] Added `infra/mosquitto/mosquitto-ci.conf` to resolve Ubuntu AppArmor `/tmp` restriction in CI.
- [x] Added ToU tariff tier (`off_peak` / `standard` / `peak`), `total_energy_kwh`, and `estimated_cost_saved_tl` (Proposal Ref [5]).

## Phase 7 — Transformer Thermal Derating Safety Layer ✅
- [x] Added `LoadBalancer.effective_feeder_limit(transformer_temp_c)` (linear derating above `65 °C`, floored at `60 A`).
- [x] Added `POST /api/derating` endpoint and live **Transformer Thermal Derating** slider in Web UI.

## Phase 8 — Charging Session History & Audit Trail ✅
- [x] Added `charging_sessions` table in `backend/database.py` tracking `energy_kwh`, `peak_current_a`, `throttle_events`, and session status.
- [x] Added `GET /api/sessions` endpoint.

## Phase 9 — Comprehensive API & Edge Resilience Test Suite ✅
- [x] Added `tests/test_api_and_features.py` covering REST endpoints, thermal derating, ToU tariff, sessions, and CSV export.

## Phase 10 — Final GitHub Issues Sync & Green CI Verification ✅
- [x] All 10 phases verified with `uv run pytest -v` and synced to GitHub Issues & GitHub Actions CI (`47181503221` green).

## Phase 11 — Web UI Live Charging Sessions & Stress-Test Summary ✅
- [x] Added live **Charging Sessions & Energy Audit** table (`GET /api/sessions`) to `frontend/index.html` & `frontend/app.js`.
- [x] Added automatic **60-Second Stress Test Verification Banner** showing final exceedance, latency, energy, and peak savings.

## Phase 12 — Dual-Mode Database Adapter (SQLite + TimescaleDB) ✅
- [x] Updated `backend/database.py` to auto-connect to TimescaleDB/PostgreSQL (`DATABASE_URL` + hypertable) with zero-config SQLite fallback.
- [x] Wired `DATABASE_URL` in `docker-compose.yml` and added optional `timescale` dependency in `pyproject.toml`.

## Phase 13 — MQTT ACL Security Verification & Issue #5 Closure ✅
- [x] Added `tests/test_security_acl.py` verifying per-device `acl.conf` isolation and live Mosquitto broker spoofing rejection.
- [x] Closed GitHub Issue `#5` after full project verification.

## Phase 14 — Live Power Topology Flow Diagram (Slide 4 Concept) ✅
- [x] Added interactive Feeder Meter $\rightarrow$ Control Core (MQTT v5 / OCPP 1.6) $\rightarrow$ EVSE #1–#4 status topology bar in `frontend/index.html`.

## Phase 15 — 100 A Radial Gauge, `tabular-nums` & 60s Timeline Stepper ✅
- [x] Added SVG radial arc gauge for the `100 A` feeder, `tabular-nums` numeric stability, and 4-stage `stress_test_60s` stepper.

## Phase 16 — Light/Dark Projector Mode & Reduced-Motion Support ✅
- [x] Added Light/Dark theme switcher (`localStorage` + Chart.js dynamic palette) and `@media (prefers-reduced-motion: reduce)`.

## Phase 17 — Live CI Badge & `v1.0.0` Release Package ✅
- [x] Added GitHub Actions CI status badge to `README.md` and published `v1.0.0` release on `CODDIOM/GridBalance`.

## Phase 18 — L1 / L2 / L3 Per-Phase Current Monitoring ✅
- [x] Added `phases` (1-phase / 3-phase) to `EVSETelemetry` and live `L1 / L2 / L3` per-phase load calculation (`phase_loads_a`) to `SystemSnapshot` and Web UI.

---

## Phase 19 — Phase-Aware UI Controls & 1P/3P EVSE Simulation ✅
- [x] Support `set_phase` (`phases: 1|3`, `assigned_phase: L1|L2|L3`) in `simulators/evse_agent.py` and `POST /api/evse/{evse_id}/action`.
- [x] Display per-EVSE phase badges (`3P` / `1P-L1` / `1P-L2` / `1P-L3`) and phase-toggle controls in `frontend/index.html` & `frontend/app.js`.

## Phase 20 — Configurable Site & Tariff Settings API ✅
- [x] Add `GET /api/config` and `POST /api/config` for runtime inspection and adjustment of `safety_margin_a` and ToU tariff rates.

## Phase 21 — OCPP 1.6J WebSocket Charge Point Adapter ✅
- [x] Add `backend/ocpp_ws.py` exposing `ws://.../ocpp/{evse_id}` for `BootNotification`, `Heartbeat`, `StatusNotification`, and `MeterValues` frames.

## Phase 22 — Automated Peak-Shaving & Energy Analytics Endpoint ✅
- [x] Add `GET /api/analytics` returning peak shaved (A/kW), total energy (kWh), cost saved (TL), per-phase utilization, and session counts.

## Phase 23 — JSON Audit Bundle & Compliance Report Export ✅
- [x] Add `GET /api/export/audit` and an **Export Audit JSON** button in the Web UI.

## Phase 24 — Simulation Speed Multiplier (`1x / 2x / 5x`) & Pause Control ✅
- [x] Add `POST /api/sim/speed` and speed-multiplier handling in `simulators/evse_agent.py` & `simulators/meter_agent.py`.

## Phase 25 — Alert Feed Severity Filtering & Clear Action ✅
- [x] Add `DELETE /api/alerts` and severity filter pills (`All`, `Critical`, `Warning`, `Info`) in the Web UI.

## Phase 26 — In-Memory SQLite Test Isolation ✅
- [x] Support `:memory:` SQLite in `backend/database.py` and `ControlCoreState` so unit tests do not pollute the workspace with `gridbalance.db`.

## Phase 27 — Comprehensive Test Suite for Phases 19–26 ✅
- [x] Add `tests/test_phases_19_26.py` covering OCPP 1.6J WebSocket, analytics, audit export, config, sim speed, and 1P/3P phase simulation.

## Phase 28 — Benchmark Report Refresh & `v1.1.0` Release Prep ✅
- [x] Refresh `docs/BENCHMARK_REPORT.md` & `docs/stress_test_report.csv`, verify `uv run pytest -v`, and sync `PLAN.md`.

---

## Phase 29 — Solar PV Self-Consumption Offset ✅
- [x] Add `solar_generation_a` (`POST /api/solar`) and `net_base_load_a` to `ControlCoreState` and `SystemSnapshot`.

## Phase 30 — Stationary BESS Peak-Shaving Support ✅
- [x] Add `bess_discharge_a` & `bess_soc_pct` (`POST /api/bess`) to inject up to `20 A` peak-shaving relief during surges.

## Phase 31 — Prometheus `/metrics` Observability Endpoint ✅
- [x] Add `GET /metrics` exposing feeder load, headroom, exceedance %, latency, and energy metrics in Prometheus format.

## Phase 32 — FastAPI Router Modularization (`backend/routers/`) ✅
- [x] Split REST endpoints from `backend/main.py` into `backend/routers/control.py` and `backend/routers/telemetry.py`.

## Phase 33 — CORS & Optional Operator API Key Guard ✅
- [x] Support `GRIDBALANCE_CORS_ORIGINS` and optional `GRIDBALANCE_API_KEY` (`X-API-Key`) on mutating endpoints.

## Phase 34 — Web UI Solar/BESS Controls & CSS Polish ✅
- [x] Add Solar PV & BESS sliders to `frontend/index.html` & `frontend/app.js`, and polish badge/filter/select styles in `frontend/styles.css`.

## Phase 35 — Jury Demo & Presentation Guide (`docs/DEMO_GUIDE.md`) ✅
- [x] Document step-by-step live jury demo flow, Docker commands, OCPP 1.6J inspection, and KPI targets.

## Phase 36 — Comprehensive Test Suite for Phases 29–35 ✅
- [x] Add `tests/test_phases_29_35.py` covering Solar PV, BESS, `/metrics`, router endpoints, and API key guard.

## Phase 37 — End-to-End Verification & Modularity Audit ✅
- [x] Run `uv run pytest -v` and verify all backend modules remain concise and typed.

## Phase 38 — `PLAN.md` Sync & `v1.2.0` Release Prep ✅
- [x] Mark Phases 29–38 complete in `PLAN.md` and push to `origin master`.

---

## Phase 39 — `scripts/run_demo.py` Docker Mosquitto Fallback ✅
- [x] Automatically fall back to `docker run eclipse-mosquitto:2.0` in `scripts/run_demo.py` when local `mosquitto` binary is unavailable.

## Phase 40 — Departure-Time & Target-SoC Urgency Weighting ✅
- [x] Add `target_soc_pct` & `departure_minutes` to `EVSETelemetry` and factor departure urgency into `SoC-Priority` water-filling.

## Phase 41 — EVSE Schedule Action API & Simulator Support ✅
- [x] Support `set_schedule` in `simulators/evse_agent.py` and `POST /api/evse/{evse_id}/action`.

## Phase 42 — Web UI Departure/Target-SoC Badge & Quick-Set Control ✅
- [x] Display target SoC & departure time and add a quick `Urgent (30m)` toggle on EVSE cards in `frontend/app.js`.

## Phase 43 — Physical Edge Hardware Client (`edge_hw/`) ✅
- [x] Add `edge_hw/esp32_mqtt_node.py` and `edge_hw/README.md` for Raspberry Pi / ESP32 MQTT v5 integration.

## Phase 44 — Prometheus + Grafana Observability Stack (`infra/monitoring/`) ✅
- [x] Add `infra/monitoring/prometheus.yml` and `infra/monitoring/grafana-dashboard.json` for `/metrics` visualization.

## Phase 45 — E2E Stress Test Docker Support ✅
- [x] Allow `tests/test_stress_simulation.py` to use Docker Mosquitto when `GRIDBALANCE_DOCKER_E2E=1` is set.

## Phase 46 — Comprehensive Test Suite for Phases 39–44 ✅
- [x] Add `tests/test_phases_39_44.py` covering departure-time urgency, `set_schedule`, `edge_hw`, and monitoring configs.

## Phase 47 — Full Verification & Benchmark Refresh ✅
- [x] Refresh `docs/BENCHMARK_REPORT.md` and run `uv run pytest -v`.

## Phase 48 — `PLAN.md` Sync & `v1.3.0` Release Prep ✅
- [x] Mark Phases 39–48 complete in `PLAN.md` and push to `origin master`.

---

## Phase 49 — V2G (Vehicle-to-Grid) Bidirectional Discharge Support ✅
- [x] Add `v2g_enabled` & `v2g_discharge_a` to `EVSETelemetry` and `v2g_total_a` offset to `ControlCoreState` & `SystemSnapshot`.

## Phase 50 — V2G Simulator & API Action (`set_v2g`) ✅
- [x] Support `set_v2g` in `simulators/evse_agent.py` and `POST /api/evse/{evse_id}/action`.

## Phase 51 — OCPP 1.6J `RemoteStartTransaction` & `RemoteStopTransaction` ✅
- [x] Add `/api/evse/{evse_id}/remote-start` & `/api/evse/{evse_id}/remote-stop` and OCPP WS frame support in `backend/ocpp_ws.py`.

## Phase 52 — Multi-Site Fleet Overview Endpoint (`GET /api/sites`) ✅
- [x] Add `GET /api/sites` in `backend/routers/telemetry.py` exposing live site & fleet summary metrics.

## Phase 53 — Web UI V2G Toggle & Remote Controls ✅
- [x] Add `V2G` toggle button on EVSE cards and V2G readout in `frontend/app.js`.

## Phase 54 — Animated Topology Flow & Live Status Pulse ✅
- [x] Add `prefers-reduced-motion`-safe pulse animation on `.topo-wire.active` and `.status-pill.online` in `frontend/styles.css`.

## Phase 55 — COM473 Jury Presentation Slide Deck (`docs/SLIDES.md`) ✅
- [x] Create a 10-slide capstone presentation outline with speaker notes in `docs/SLIDES.md`.

## Phase 56 — Comprehensive Test Suite for Phases 49–54 ✅
- [x] Add `tests/test_phases_49_54.py` covering V2G, RemoteStart/Stop, `/api/sites`, and OCPP WS.

## Phase 57 — Full Verification & Benchmark Refresh ✅
- [x] Refresh `docs/BENCHMARK_REPORT.md` and run `uv run pytest -v`.

## Phase 58 — `PLAN.md` Sync & `v1.4.0` Release Prep ✅
- [x] Mark Phases 49–58 complete in `PLAN.md` and push to `origin master`.

---

## Phase 59 — Rolling Base-Load & Headroom Forecaster (`backend/forecaster.py`) ✅
- [x] Add lightweight moving-average + trend `LoadForecaster` predicting `+5m` and `+15m` base load and EV headroom.

## Phase 60 — Load Forecast Endpoint (`GET /api/forecast`) ✅
- [x] Expose `GET /api/forecast` returning predicted base load, headroom, and congestion risk (`low` / `medium` / `high`).

## Phase 61 — Dynamic Spot-Price Tariff Engine (`POST /api/tariff/spot`) ✅
- [x] Support live spot-price override (`TL/kWh`) in `ControlCoreState` and `POST /api/tariff/spot`.

## Phase 62 — Session Filtering (`GET /api/sessions?evse_id=&status=`) ✅
- [x] Add optional `evse_id` and `status` filtering in `TelemetryDatabase.list_sessions` and `GET /api/sessions`.

## Phase 63 — Filtered CSV Export (`GET /api/export/csv?mode=`) ✅
- [x] Add optional `mode` (`equal` / `soc_priority`) filtering to `GET /api/export/csv`.

## Phase 64 — Web UI Forecast Pill & Session Filters ✅
- [x] Display `+5m` load forecast & congestion risk in `Overview` and add EVSE/status filters in `Audit & Sessions`.

## Phase 65 — Comprehensive Test Suite for Phases 59–64 ✅
- [x] Add `tests/test_phases_59_64.py` covering `LoadForecaster`, `/api/forecast`, `/api/tariff/spot`, and filtered exports/sessions.

## Phase 66 — Full Repo Audit (`proje-denetle`) & Modularity Check ✅
- [x] Verify 0 oversized files (`<= 500` lines), 0 secrets, and 0 tracked `.env` files.

## Phase 67 — Full Test Verification & Benchmark Refresh ✅
- [x] Refresh `docs/BENCHMARK_REPORT.md` and run `uv run pytest -v`.

## Phase 68 — `PLAN.md` Sync & `v1.5.0` Release Prep ✅
- [x] Mark Phases 59–68 complete in `PLAN.md` and push to `origin master`.

---

## Phase 69 — Prometheus + Grafana Docker Compose Overlay (`docker-compose.monitoring.yml`) ✅
- [x] Add `docker-compose.monitoring.yml` for one-command Prometheus + Grafana observability.

## Phase 70 — Bilingual TR / EN Web UI Switcher (`frontend/i18n.js`) ✅
- [x] Add `EN / TR` language toggle in the topbar translating navbar, KPIs, and section headers.

## Phase 71 — Web UI Dynamic Spot Tariff Control ✅
- [x] Add Spot Price (`TL/kWh`) input + `Apply` / `Auto ToU` controls in `DER & Thermal Controls`.

## Phase 72 — Web UI OCPP `RemoteStart` / `RemoteStop` Control ✅
- [x] Add `Remote` OCPP transaction start/stop button on EVSE cards.

## Phase 73 — Live Site Fleet Header Sync (`GET /api/sites`) ✅
- [x] Sync live site name from `GET /api/sites` into the dashboard header.

## Phase 74 — Capstone Final Report Summary (`docs/FINAL_REPORT.md`) ✅
- [x] Create `docs/FINAL_REPORT.md` summarizing COM473 architecture, KPIs, and deliverables.

## Phase 75 — Comprehensive Test Suite for Phases 69–74 ✅
- [x] Add `tests/test_phases_69_74.py` validating monitoring compose, `i18n.js`, `FINAL_REPORT.md`, and API integration.

## Phase 76 — Repo Audit (`proje-denetle`) & Modularity Check ✅
- [x] Verify 0 oversized files (`<= 500` lines), 0 secrets, and 0 tracked `.env` files.

## Phase 77 — Full Test Verification (`GRIDBALANCE_DOCKER_E2E=1`) ✅
- [x] Run the complete test suite including Docker Mosquitto E2E stress test.

## Phase 78 — `PLAN.md` Sync & `v1.6.0` Release Prep ✅
- [x] Mark Phases 69–78 complete in `PLAN.md`, tag `v1.6.0`, and push to `origin master`.

---

## Phase 79 — Per-EVSE Real-Time Session Cost (`cost_tl`) Tracking ✅
- [x] Track `cost_tl` in `ControlCoreState._update_session` and persist in `charging_sessions` (`backend/database.py`).

## Phase 80 — OCPP 1.6J `GetConfiguration` & `Reset` Support ✅
- [x] Support `GetConfiguration` & `Reset` frames in `backend/ocpp_ws.py` and `POST /api/evse/{evse_id}/reset`.

## Phase 81 — Energy & Cost Billing Endpoint (`GET /api/billing`) ✅
- [x] Add `GET /api/billing` returning per-EVSE kWh, session cost (`TL`), active tariff, and total savings.

## Phase 82 — Web UI Session Cost Column (`Audit & Sessions`) ✅
- [x] Display `Cost (TL)` column in the `Charging Sessions & Energy Audit` table.

## Phase 83 — Live Per-EVSE Current vs. OCPP Cap Bar Chart ✅
- [x] Add `#evseBarChart` in `Chargers & Control` updating live over WebSocket.

## Phase 84 — `TR / EN` Localization for Billing & Bar Chart ✅
- [x] Add `th_cost` and `evse_bar_title` translations to `frontend/i18n.js`.

## Phase 85 — Comprehensive Test Suite for Phases 79–84 ✅
- [x] Add `tests/test_phases_79_84.py` covering `cost_tl`, `/api/billing`, `/api/evse/{id}/reset`, and OCPP WS `GetConfiguration` / `Reset`.

## Phase 86 — Repo Audit (`proje-denetle`) & Modularity Check ✅
- [x] Verify 0 oversized files (`<= 500` lines), 0 secrets, and 0 tracked `.env` files.

## Phase 87 — Full Test Verification (`GRIDBALANCE_DOCKER_E2E=1`) & Live Demo Refresh ✅
- [x] Run all tests including Docker Mosquitto E2E and refresh `http://127.0.0.1:8001`.

## Phase 88 — `PLAN.md` Sync & `v1.7.0` Release Prep ✅
- [x] Mark Phases 79–88 complete in `PLAN.md`, tag `v1.7.0`, and push to `origin master`.

---

## Phase 89 — Backend `SessionManager` Extraction (`backend/session_manager.py`) ✅
- [x] Extract active/completed session & `cost_tl` tracking from `backend/control_core.py` into `backend/session_manager.py`.

## Phase 90 — Audit & Sessions Live Billing Summary Strip ✅
- [x] Display live `Total Energy (kWh)`, `Session Cost (TL)`, and `Peak Savings (TL)` in `Audit & Sessions` via `/api/billing`.

## Phase 91 — Browser Demo Mode (`demo-sim.js`) Full Parity ✅
- [x] Add `/api/billing` and `/api/evse/{id}/reset` handlers to `frontend/demo-sim.js` for GitHub Pages parity.

## Phase 92 — Edge-Case, Overload & Modularity Test Suite (`tests/test_phases_89_96.py`) ✅
- [x] Add unit tests for `SessionManager`, extreme overload (`95 A` base), `demo-sim.js` parity, and `<= 500` line modularity.

## Phase 93 — Security & Static Code Audit ✅
- [x] Verify all backend/frontend/simulator files `<= 500` lines, 0 secrets, and 100% passing test suite.

## Phase 94 — Benchmark Report Refresh (`scripts/generate_report.py`) ✅
- [x] Refresh `docs/BENCHMARK_REPORT.md` & `docs/stress_test_report.csv`.

## Phase 95 — Git Commit, Push & GitHub Issues Sync ✅
- [x] Commit and push Phases 89–96 to `origin master` and sync GitHub Issues.

## Phase 96 — Final GitHub Actions CI & Pages Deploy Verification ✅
- [x] Verify both `GridBalance-IoT CI` and `Deploy Web Console to GitHub Pages` complete green.

---

## Phase 97 — Billing Summary `TR / EN` Localization (`i18n.js`) ✅
- [x] Add `bill_energy_lbl`, `bill_cost_lbl`, and `bill_saved_lbl` translations in `frontend/i18n.js` and `frontend/index.html`.

## Phase 98 — Final Test Verification & Milestone 100 Sync ✅
- [x] Verify all 39+ unit, API, ACL, modularity, and E2E Mosquitto v5 tests pass via `uv run pytest -v`.

## Phase 99 — GitHub Issue #12 Sync & `origin/master` Push ✅
- [x] Commit and push Phase 97–100 changes to `origin master` and close GitHub Issue `#12`.

## Phase 100 — `v2.0.0` Capstone Release & Green CI Verification ✅
- [x] Publish `v2.0.0` GitHub Release on `CODDIOM/GridBalance` and confirm green CI & GitHub Pages deployment.

---

## Phase 102 — CC/CV Battery BMS Taper & Headroom Reclamation ✅
- [x] Added `bms_taper_cap_a(soc_pct)` (`32 A` $\le 80\%$ SoC, linear taper to `6 A` at `100%` SoC) in `shared/config.py`, `simulators/evse_agent.py`, and `backend/load_balancer.py` so unused taper current is automatically reclaimed for lower-SoC EVs.

## Phase 103 — Live Base-Load Slider & One-Click Demo Reset ✅
- [x] Added `POST /api/sim/base-load` & `POST /api/reset-demo` (cleaning duplicate `/api/tariff/spot` in `backend/routers/control.py`), wired UI controls in `frontend/index.html` & `frontend/app.js`, and synced `frontend/demo-sim.js`.

## Phase 104 — Advanced Feature & Taper Verification Suite ✅
- [x] Added `tests/test_advanced_features.py` verifying CC/CV taper reclamation, `/api/sim/base-load`, `/api/reset-demo`, and GitHub Pages parity.

## Phase 105 — Browser Demo (`demo-sim.js`) CC/CV BMS Taper Parity ✅
- [x] Synced `bmsCap` CC/CV taper & headroom reclamation into `frontend/demo-sim.js` for 100% GitHub Pages parity.

## Phase 106 — 24-Hour Accelerated Daily Cycle (`daily_24h_cycle`) ✅
- [x] Added 48-second accelerated 24h cycle (`00:00–08:00` Night `20 A` $\rightarrow$ `08:00–16:00` Midday Solar `45 A / 25 A PV` $\rightarrow$ `16:00–24:00` Evening Peak `60 A`) in `control_core.py`, `control.py`, `index.html`, and `demo-sim.js`.

## Phase 107 — Live VIP Priority Toggle (`priority: 3` vs `1`) ✅
- [x] Added `set_priority` support in `evse_agent.py`, `control.py`, `app.js`, and `demo-sim.js` with live `VIP` badge on EVSE cards.

## Phase 108 — Printable / PDF Report View (`@media print`) ✅
- [x] Added `@media print` rules in `frontend/styles.css` and **Print / PDF** button in `Audit & Sessions`.

## Phase 109 — Real-World Campus Meter & EV Fleet Dataset (`data/istanbul_campus_dataset.json`) ✅
- [x] Added 24-hour metered campus building load + solar irradiance dataset and real EV fleet profiles (`Togg T10X`, `Tesla Model 3`, `Renault Zoe`, `BYD Atto 3`).

## Phase 110 — Real-Data Replay & Custom CSV Upload (`POST /api/dataset/replay`) ✅
- [x] Added `real_data_replay` scenario, `POST /api/dataset/replay`, **Real Campus Data** & **Upload CSV** controls, and full `demo-sim.js` parity.

## Phase 111 — Real-Data Replay Verification Suite ✅
- [x] Verified `real_data_replay`, custom CSV upload, and `demo-sim.js` dataset parity in `tests/test_advanced_features.py`.

## Phase 112 — Automatic Kaggle CSV Detector (`kW / W / MW` $\rightarrow$ `400 V` Amper) ✅
- [x] Added `parseSmartMeterCSV` in `frontend/audit.js` supporting `;`/`,` delimiters, `Global_active_power`, `kW`, `Power`, `AC_POWER`, `Watt`, and `MW` auto-normalization (`15–82 A`), plus `data/sample_kaggle_smart_meter.csv`.

---

## Phase 113 — Kaggle Dataset Preview & Normalization Summary ✅
- [x] Added `#dataset-status` pill showing uploaded filename, row count, and normalized min–max Amperage range.

## Phase 114 — Grid Voltage Sag / Swell Simulator (`POST /api/grid/voltage`) ✅
- [x] Added `voltage_v` (`360–420 V`) to `ControlCoreState`, `SystemSnapshot`, `POST /api/grid/voltage`, and `demo-sim.js` with anomaly alerts outside `380–415 V`.

## Phase 115 — Grid Voltage Slider in Web UI ✅
- [x] Added `Grid Voltage` slider in `DER & Thermal Controls` (`frontend/index.html` & `frontend/app.js`).

## Phase 116 — EVSE Ground-Fault Injection & Clear (`POST /api/evse/{id}/fault`) ✅
- [x] Added fault/clear-fault simulation in `control.py`, `evse_agent.py`, `app.js`, and `demo-sim.js`.

## Phase 117 — Feeder Load-Factor & Active Chargers Analytics ✅
- [x] Added `feeder_load_factor_pct` and `active_chargers` to `GET /api/analytics`.

## Phase 118 — One-Click Sample Kaggle CSV Download ✅
- [x] Added **Sample CSV** button (`downloadSampleCSV()`) in `Scenarios & Stress Test` for instant GitHub Pages testing.

## Phase 119 — Bilingual `TR / EN` Localization for New Controls ✅
- [x] Added `der_voltage`, `lbl_base_slider`, `btn_24h_cycle`, `btn_real_data`, `btn_upload_csv`, and `btn_sample_csv` to `frontend/i18n.js`.

## Phase 120 — Comprehensive Test Suite (`tests/test_phases_113_122.py`) ✅
- [x] Verified voltage sag/swell, fault injection, analytics load factor, and UI/demo parity.

## Phase 121 — Benchmark Report & `PLAN.md` Sync ✅
- [x] Refreshed `docs/BENCHMARK_REPORT.md` and updated `PLAN.md` through Phase 122.

## Phase 122 — Full `pytest` Verification, Git Push & GitHub Issues Sync ✅
- [x] Verified all tests pass, pushed to `origin master`, and closed GitHub Issue `#17`.

## Phase 123 — Under-Voltage Protection & Sag Derating ✅
- [x] Updated `LoadBalancer.effective_feeder_limit` (`backend/load_balancer.py`) and `ControlCoreState` (`backend/control_core.py`) to apply automatic sag derating below `380 V` (`max(0.75, voltage_v / 400.0)`), plus `grid_quality_status` (`nominal` / `sag_derating` / `swell_warning`) in `SystemSnapshot` and `demo-sim.js`.

## Phase 124 — Interactive EV Profile Preset Selector (`remote-start`) ✅
- [x] Extended `RemoteStartRequest` (`backend/routers/control.py`) with `vehicle_model` and `initial_soc`, and added an interactive EV profile `<select>` (`Togg T10X`, `Tesla Model 3`, `Renault Zoe`, `BYD Atto 3`) on EVSE cards in `frontend/app.js` and `frontend/demo-sim.js`.

## Phase 125 — Live Power Quality Badge in Overview ✅
- [x] Added `#power-quality-badge` (`400 V · 50.0 Hz · NOMINAL`) in `frontend/index.html` and synced live color-coded sag/swell status in `frontend/app.js`.

## Phase 126 — Sustainability & `CO₂` Avoided Analytics ✅
- [x] Added `co2_avoided_kg` to `GET /api/analytics` (`backend/control_core.py`), `#bill-co2` KPI in `Audit & Sessions` (`frontend/index.html`, `frontend/audit.js`), and bilingual `bill_co2_lbl` in `frontend/i18n.js`.

## Phase 127 — Comprehensive Test Suite (`tests/test_phases_123_127.py`) & Git Sync ✅
- [x] Added `tests/test_phases_123_127.py` verifying sag derating, EV presets, `CO₂` analytics, and UI/demo parity, and verified with `uv run pytest -v`.

## Phase 128 — 3-Phase Imbalance Monitor & Auto-Balance Phases ✅
- [x] Added `phase_imbalance_a` (`> 20 A` warning) in `control_core.py`, `POST /api/phases/auto-balance` in `control.py`, `#phase-imbalance-pill`, and **Auto-Balance Phases** button across `app.js` and `demo-sim.js`.

## Phase 129 — Auto-BESS Automation (Solar Surplus Capture + Peak Shaving) ✅
- [x] Added `auto_bess_enabled` in `ControlCoreState`, `POST /api/bess/auto`, and **Auto BESS** toggle across `index.html`, `app.js`, and `demo-sim.js`.

## Phase 130 — OCPP 1.6J Live Protocol Console (`GET /api/ocpp/logs`) ✅
- [x] Added `ocpp_log` in `control_core.py`, `GET /api/ocpp/logs` in `telemetry.py`, and `#ocpp-live-list` live protocol frame viewer in `Audit & Sessions` (`audit.js` + `demo-sim.js`).

## Phase 131 — Unmanaged vs. GridBalance Live Comparison Pill ✅
- [x] Added `#compare-pill` in Overview (`index.html` & `app.js`) showing live unmanaged peak vs. GridBalance managed current and trip-prevention status.

## Phase 132 — Full Test Suite (`tests/test_phases_128_132.py`) & Git Sync ✅
- [x] Added `tests/test_phases_128_132.py` verifying phase auto-balance, Auto-BESS, OCPP live logs, and UI/demo parity, verified with `uv run pytest -v`, and pushed to `origin master`.

## Phase 133 — Transformer Thermal Drift Physics (`POST /api/derating/auto`) ✅
- [x] Added `auto_thermal_enabled` and `POST /api/derating/auto` (`control_core.py`, `control.py`) simulating transformer heating above `75 A` and cooling below `75 A`.

## Phase 134 — EVSE Charging ETA Display (`app.js`) ✅
- [x] Added live estimated time-to-target (`ETA ~XXm`) on active EVSE cards based on remaining SoC and real-time `power_kw`.

## Phase 135 — 30-Day Monthly Savings Projection (`GET /api/billing`) ✅
- [x] Added `projected_monthly_savings_tl` in `get_billing()` (`control_core.py`, `demo-sim.js`), `#bill-monthly-proj` in `Audit & Sessions`, and `bill_monthly_lbl` in `i18n.js`.

## Phase 136 — Keyboard Shortcuts & Accessibility (`aria-live="polite"`) ✅
- [x] Added `1`/`2`/`3` tab navigation and `p` Print/PDF keyboard shortcuts in `frontend/app.js`, plus `aria-live="polite"` on `#alert-list`.

## Phase 137 — Test Suite (`tests/test_phases_133_137.py`) & Git Sync ✅
- [x] Added `tests/test_phases_133_137.py`, verified full suite with `uv run pytest -v`, and pushed to `origin master`.

## Phase 138 — Auto Thermal UI Toggle & `demo-sim.js` Parity ✅
- [x] Added `auto_thermal_enabled` to `SystemSnapshot` (`shared/models.py`, `control_core.py`), `#btn-auto-thermal` in `index.html`, `toggleAutoThermal` in `app.js`, and `/api/derating/auto` thermal drift in `demo-sim.js`.

## Phase 139 — GitHub Pages Cache-Busting (`v2.4.0`) ✅
- [x] Updated static script query strings in `frontend/index.html` from `?v=2.3.2` to `?v=2.4.0`.

## Phase 140 — Documentation & Presentation Sync (`v2.4.0`) ✅
- [x] Updated `README.md`, `docs/FINAL_REPORT.md`, and `docs/SLIDES.md` with `v2.4.0` capabilities and `64+` test results.

## Phase 141 — JS Syntax Check, Parity Tests (`tests/test_phases_138_141.py`) & Git Sync ✅
- [x] Added `node --check` JS syntax verification and parity/doc checks in `tests/test_phases_138_141.py`, verified with `uv run pytest -v`, and pushed to `origin master`.

## Phase 142 — EVSE Card Target SoC Quick-Toggle (`80% / 100%`) ✅
- [x] Added `toggleTargetSoC` on EVSE cards (`app.js`) and in-memory `set_schedule` update in `control.py`.

## Phase 143 — Feeder Frequency (`frequency_hz`) & Power Factor (`power_factor`) Telemetry ✅
- [x] Added `frequency_hz` and `power_factor` to `SystemSnapshot` (`shared/models.py`, `control_core.py`, `demo-sim.js`) and live `#power-quality-badge` display (`app.js`).

## Phase 144 — Detailed `GET /api/health` Diagnostics (`v2.5.0`) ✅
- [x] Enriched `GET /api/health` (`telemetry.py`) with `version`, `total_cycles`, `active_evses`, and `active_scenario`.

## Phase 145 — Clear OCPP 1.6J Console (`DELETE /api/ocpp/logs`) ✅
- [x] Added `DELETE /api/ocpp/logs` (`telemetry.py`, `demo-sim.js`) and **Clear** button (`index.html`, `audit.js`).

## Phase 146 — Charging Sessions CSV Export (`GET /api/sessions/export`) ✅
- [x] Added `GET /api/sessions/export` (`telemetry.py`, `demo-sim.js`) and **Sessions CSV** download link in `Audit & Sessions`.

## Phase 147–148 — `v2.5.0` Cache-Busting & Bilingual `i18n.js` (`EN / TR`) ✅
- [x] Bumped static script versions to `?v=2.5.0` (`index.html`) and added `btn_sessions_csv` / `btn_clear_ocpp` (`i18n.js`).

## Phase 149–151 — Test Suite (`tests/test_phases_142_151.py`), `PLAN.md` Sync & Git Push ✅
- [x] Added `tests/test_phases_142_151.py`, synced `PLAN.md` & `README.md`, verified with `uv run pytest -v`, and pushed to `origin master`.

## Phase 152 — Peak Power (`managed_power_kw` & `unmanaged_power_kw`) Telemetry ✅
- [x] Added `managed_power_kw` and `unmanaged_power_kw` to `SystemSnapshot` (`shared/models.py`, `control_core.py`, `demo-sim.js`) and live `#compare-pill` display (`app.js`).

## Phase 153 — OCPP 1.6J `TriggerMessage` (`MeterValues`) Endpoint & Button ✅
- [x] Added `POST /api/evse/{evse_id}/trigger-meter` (`control.py`, `demo-sim.js`) and **Trigger MeterValues** button in `OCPP 1.6J Live Protocol Console` (`index.html`, `audit.js`).

## Phase 154–156 — Print Report Header, `v2.6.0` Cache-Busting, Tests (`tests/test_phases_152_156.py`) & Git Sync ✅
- [x] Added `#print-report-meta` timestamped header, `btn_trigger_ocpp` (`i18n.js`), `?v=2.6.0` cache-busting, and `tests/test_phases_152_156.py`.

## Phase 157 — OCPP 1.6J `GetConfiguration` Endpoint & Live Console Button ✅
- [x] Added `POST /api/evse/{evse_id}/get-config` (`control.py`, `demo-sim.js`) and **GetConfiguration** button in `OCPP 1.6J Live Protocol Console` (`index.html`, `audit.js`).

## Phase 158 — `CO₂` Annual Tree-Equivalent Analytics (`co2_avoided_trees_eq`) ✅
- [x] Added `co2_avoided_trees_eq` in `get_analytics()` (`control_core.py`) and live tree-equivalent readout next to `#bill-co2` (`audit.js`).

## Phase 159 — Bulk Fleet Control (`POST /api/evses/bulk` Plug All / Unplug All) ✅
- [x] Added `POST /api/evses/bulk` (`control.py`, `demo-sim.js`) and **Plug All / Unplug All** buttons (`index.html`, `audit.js`).

## Phase 160–161 — `v2.7.0` Cache-Busting, `i18n.js`, Tests (`tests/test_phases_157_161.py`) & Git Sync ✅
- [x] Bumped `?v=2.7.0`, added `btn_get_config` / `btn_plug_all` / `btn_unplug_all` (`i18n.js`), verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 162 — OCPP 1.6J `ChangeAvailability` (`Operative / Inoperative`) ✅
- [x] Added `POST /api/evse/{evse_id}/availability` (`control.py`, `demo-sim.js`) with OCPP console logging and offline/restore state handling.

## Phase 163 — Live Executive KPI Summary Endpoint (`GET /api/summary`) ✅
- [x] Added `GET /api/summary` (`telemetry.py`, `demo-sim.js`) and **Summary JSON** link in `Alert & Audit Feed` (`index.html`).

## Phase 164–166 — `v2.8.0` Cache-Busting, `README.md` Sync, Tests (`tests/test_phases_162_166.py`) & Git Sync ✅
- [x] Bumped `?v=2.8.0`, added `btn_summary_json` (`i18n.js`), updated `README.md`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 167–168 — OCPP 1.6J `UnlockConnector` & `ClearCache` Endpoints + UI Controls ✅
- [x] Added `POST /api/evse/{evse_id}/unlock` and `POST /api/evse/{evse_id}/clear-cache` (`control.py`, `demo-sim.js`) plus **Unlock EVSE-1** and **ClearCache** buttons (`index.html`, `audit.js`, `i18n.js`).

## Phase 169 — Live KPI Compliance Endpoint (`GET /api/benchmark`) ✅
- [x] Added `GET /api/benchmark` (`telemetry.py`, `demo-sim.js`) and **Benchmark JSON** link in `Alert & Audit Feed`.

## Phase 170–171 — `v2.9.0` Cache-Busting, Tests (`tests/test_phases_167_171.py`) & Git Sync ✅
- [x] Bumped `?v=2.9.0`, added `tests/test_phases_167_171.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 172 — Real UCI / Kaggle 24h Smart-Meter Dataset (`data/uci_kaggle_24h.json`) & `GET /api/datasets` ✅
- [x] Added `data/uci_kaggle_24h.json` (`400 V` 3-phase scaled kW $\rightarrow$ A), `GET /api/datasets` (`telemetry.py` with EPDK ToU & TEİAŞ `0.42 kg CO₂/kWh` metadata), and `POST /api/dataset/preset` (`control.py`, `scenario_orchestrator.py`).

## Phase 173 — Live Simulated Dataset Hour (`dataset_hour`) in `SystemSnapshot` ✅
- [x] Added `dataset_hour` to `SystemSnapshot` (`shared/models.py`, `control_core.py`, `demo-sim.js`) and live `#scenario-badge` display (`app.js`).

## Phase 174–176 — UCI/Kaggle UI Preset, `v3.1.0` Cache-Busting, Tests (`tests/test_phases_172_176.py`) & Git Sync ✅
- [x] Added **UCI / Kaggle 24h** button (`index.html`, `audit.js`, `i18n.js`), bumped `?v=3.1.0`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 177 — Real EV Battery Capacities (`88.5 / 60.0 / 52.0 / 60.4 kWh`) in ETA ✅
- [x] Updated `frontend/app.js` EVSE ETA calculation to use each vehicle's real battery capacity (`Togg T10X`, `Tesla Model 3`, `Renault Zoe`, `BYD Atto 3`).

## Phase 178 — Real-Time EPDK 3-Time ToU Hour Schedule (`22–06 / 06–17 / 17–22`) ✅
- [x] Updated `ControlCoreState._tou_tariff()` (`control_core.py`) and `demo-sim.js` to resolve `off_peak`, `standard`, and `peak` directly from `dataset_hour` during real-data replay.

## Phase 179–181 — Dataset Detail Endpoint (`GET /api/datasets/{id}`), `v3.2.0` & Tests (`tests/test_phases_177_181.py`) ✅
- [x] Added `GET /api/datasets/{dataset_id}` (`telemetry.py`), updated `README.md` (`v3.2.0`), bumped `?v=3.2.0`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 182 — Real EV Fleet Profiles API (`GET /api/fleet/profiles`) ✅
- [x] Added `GET /api/fleet/profiles` (`telemetry.py`, `demo-sim.js`) serving real EV fleet specs directly from `data/istanbul_campus_dataset.json`.

## Phase 183–184 — Per-EVSE Billing Breakdown Strip & `Datasets JSON` Link ✅
- [x] Added `#per-evse-billing-strip` (`index.html`, `audit.js`, `demo-sim.js`) displaying live per-EVSE kWh & TL totals, plus `Datasets JSON` toolbar link.

## Phase 185–186 — `v3.3.0` Cache-Busting, `i18n.js`, Tests (`tests/test_phases_182_186.py`) & Git Sync ✅
- [x] Bumped `?v=3.3.0`, added `btn_datasets_json` (`i18n.js`), verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 187–188 — Live Solar PV Share (`solar_share_pct` & `solar_kw`) in `/api/summary` & UI ✅
- [x] Enriched `GET /api/summary` (`telemetry.py`, `demo-sim.js`) with `solar_kw`, `net_base_kw`, `solar_share_pct`, and `dataset_hour`, and added `#bill-solar-share` KPI (`index.html`, `audit.js`).

## Phase 189 — One-Click `Reset Filters` in Audit & Sessions ✅
- [x] Added `resetSessionFilters()` (`index.html`, `audit.js`, `i18n.js`) to clear EVSE and status filters in one click.

## Phase 190–191 — `v3.4.0` Cache-Busting, Tests (`tests/test_phases_187_191.py`) & Git Sync ✅
- [x] Bumped `?v=3.4.0`, added `tests/test_phases_187_191.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 192 — Real-World Solar PV Forecast (`GET /api/solar/forecast`) ✅
- [x] Added `GET /api/solar/forecast` (`telemetry.py`, `demo-sim.js`) returning next-3 real PV irradiance intervals and peak solar hour (`12:00`, `27.4 A`) plus **Solar JSON** link (`index.html`).

## Phase 193–194 — Fleet Readiness (`avg_soc_pct` & `ready_evs`) KPI ✅
- [x] Added `avg_soc_pct` and `ready_evs` to `GET /api/summary` (`telemetry.py`, `demo-sim.js`) and `#bill-fleet-soc` KPI (`index.html`, `audit.js`, `i18n.js`).

## Phase 195–196 — `v3.5.0` Cache-Busting, Tests (`tests/test_phases_192_196.py`) & Git Sync ✅
- [x] Bumped `?v=3.5.0`, added `tests/test_phases_192_196.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 197–198 — EPDK 3-Time ToU Schedule API (`GET /api/tariffs/epdk`) & `EPDK JSON` Link ✅
- [x] Added `GET /api/tariffs/epdk` (`telemetry.py`, `demo-sim.js`) exposing official EPDK time windows, active tier, and `0.42 kg CO₂/kWh` factor, plus **EPDK JSON** link (`index.html`, `i18n.js`).

## Phase 199–200 — `v3.6.0` Milestone Sync, Tests (`tests/test_phases_197_200.py`) & Git Push ✅
- [x] Synced `docs/SLIDES.md` (`v3.6.0`, `85+` tests), bumped `?v=3.6.0`, added `tests/test_phases_197_200.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 201–202 — EPDK Peak-vs-Off-Peak Savings (`peak_vs_off_peak_savings_pct`) & `Fleet JSON` Link ✅
- [x] Enriched `GET /api/tariffs/epdk` (`telemetry.py`, `demo-sim.js`) with `peak_vs_off_peak_savings_pct` (`62.2%`), and added **Fleet JSON** (`/api/fleet/profiles`) link (`index.html`, `i18n.js`).

## Phase 203–205 — `v3.7.0` Cache-Busting, Tests (`tests/test_phases_201_205.py`) & Git Push ✅
- [x] Bumped `?v=3.7.0` (`index.html`), added `tests/test_phases_201_205.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 206–207 — 24h Solar PV Yield (`total_solar_kwh_24h`, `peak_solar_kw`) & `grid_co2_kg_per_kwh` ✅
- [x] Enriched `GET /api/solar/forecast` (`telemetry.py`, `demo-sim.js`) with `peak_solar_kw` and `total_solar_kwh_24h`, and `GET /api/summary` with `version: "3.8.0"` and `grid_co2_kg_per_kwh: 0.42`.

## Phase 208–210 — `v3.8.0` `README.md` Sync, Tests (`tests/test_phases_206_210.py`) & Git Push ✅
- [x] Synced `README.md` (`v3.8.0 Highlights`, `89+` tests), bumped `?v=3.8.0` (`index.html`), added `tests/test_phases_206_210.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 211–212 — Enriched `/api/health` (`v3.9.0`, `feeder_limit_a`, `dataset_hour`) & `Health JSON` Link ✅
- [x] Updated `GET /api/health` (`telemetry.py`, `demo-sim.js`) with `version: "3.9.0"`, `dataset_hour`, and `feeder_limit_a: 100.0`, plus **Health JSON** toolbar link (`index.html`, `i18n.js`).

## Phase 213–215 — `v3.9.0` Cache-Busting, Tests (`tests/test_phases_211_215.py`) & Git Push ✅
- [x] Bumped `?v=3.9.0` (`index.html`), added `tests/test_phases_211_215.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 216–217 — OCPP 1.6J Live Log Export (`GET /api/export/ocpp`) & `OCPP JSON` Link ✅
- [x] Added `GET /api/export/ocpp` (`telemetry.py`, `demo-sim.js`) exporting OCPP 1.6J protocol frames as downloadable JSON, plus **OCPP JSON** toolbar link (`index.html`, `i18n.js`).

## Phase 218–220 — `v3.10.0` Cache-Busting, Tests (`tests/test_phases_216_220.py`) & Git Push ✅
- [x] Bumped `/api/health`, `/api/summary`, and `?v=3.10.0` (`index.html`), added `tests/test_phases_216_220.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 221–222 — Site & EPDK Config Export (`GET /api/export/config`) & `Config JSON` Link ✅
- [x] Added `GET /api/export/config` (`telemetry.py`, `demo-sim.js`) exporting site limits, allocation mode, ToU rates, and TEİAŞ `0.42` factor (`gridbalance_config.json`), plus **Config JSON** link (`index.html`, `i18n.js`).

## Phase 223–225 — `v3.11.0` Cache-Busting, Tests (`tests/test_phases_221_225.py`) & Git Push ✅
- [x] Bumped `/api/health`, `/api/summary`, `/api/export/ocpp`, and `?v=3.11.0` (`index.html`), added `tests/test_phases_221_225.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 226–228 — Pure Light Theme, Glassmorphic Topbar & Smooth Animations (`v3.12.0`) ✅
- [x] Removed dark mode toggle (`index.html`), enforced crisp Light Theme (`styles.css`, `chart.js`), added sticky glassmorphic `.topbar`, `@keyframes fadeSlideUp` view/card entrances, hover elevation, smooth progress/gauge transitions, and `prefers-reduced-motion` support.

## Phase 229–232 — `GET /api/analytics/efficiency`, Charging Glow & `v3.13.0` ✅
- [x] Added `GET /api/analytics/efficiency` (`telemetry.py`, `demo-sim.js`), **Efficiency JSON** link (`index.html`, `i18n.js`), `.evse-card.charging` animated pulse (`chargingGlow`) + `:focus-visible` ring (`styles.css`), bumped `?v=3.13.0`, added `tests/test_phases_229_232.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 233–236 — Live EPDK & Peak-Shaving Overview Strip, 100+ Tests & Presentation Sync (`v3.14.0`) ✅
- [x] Added `#overview-epdk-strip` (`index.html`, `styles.css`, `i18n.js`) polling `/api/tariffs/epdk` & `/api/analytics/efficiency` (`audit.js`, `demo-sim.js`), verified live `run_demo.py` HTTP endpoints, synced `README.md` & `docs/SLIDES.md` (`v3.14.0`, `100+` tests), added `tests/test_phases_233_236.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 237–240 — 24h Real-Data Time Scrubber, Print Report Polish, CI/Pages & Docker Check (`v3.15.0`) ✅
- [x] Added `POST /api/dataset/hour` (`telemetry.py`, `demo-sim.js`) and `#dataset-hour-slider` (`index.html`, `audit.js`, `styles.css`, `i18n.js`), polished `@media print` + `print-report-meta` (`v3.15.0`), verified live GitHub Pages/CI + Docker Compose/TLS config, added `tests/test_phases_237_240.py`, and pushed to `origin master`.

## Phase 241–244 — Critical Hour Shortcuts, Demo Script & `v3.16.0` ✅
- [x] Added one-click critical hour buttons (`03:00 Off-Peak`, `12:00 Solar Peak`, `19:00 Peak`) via `jumpDatasetHour()` (`index.html`, `audit.js`, `styles.css`, `i18n.js`), created `docs/DEMO_SCRIPT.md`, bumped `?v=3.16.0`, added `tests/test_phases_241_244.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 245–248 — 24h Auto-Play Time Scrubber & `v3.17.0` ✅
- [x] Added `#btn-scrubber-play` (`toggleScrubberPlay()`, 1.5 s 24h loop) with active gradient highlight (`index.html`, `audit.js`, `styles.css`, `i18n.js`), bumped `?v=3.17.0`, added `tests/test_phases_245_248.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 249–252 — Unified Executive Endpoint (`GET /api/system/overview`) & `v3.18.0` ✅
- [x] Added `GET /api/system/overview` (`telemetry.py`, `demo-sim.js`) combining health, summary, active EPDK tier, and peak-shaving kW, plus **Overview JSON** link (`index.html`, `i18n.js`), bumped `?v=3.18.0`, added `tests/test_phases_249_252.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 253–256 — Self-Documenting Endpoint Catalog (`GET /api/system/endpoints`) & `v3.19.0` ✅
- [x] Added `GET /api/system/endpoints` (`telemetry.py`, `demo-sim.js`) and **API JSON** toolbar link (`index.html`, `i18n.js`), bumped `?v=3.19.0`, added `tests/test_phases_253_256.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 257–260 — KPI Compliance Endpoint (`GET /api/system/kpis`) & `v3.20.0` ✅
- [x] Added `GET /api/system/kpis` (`telemetry.py`, `demo-sim.js`) and **KPI JSON** toolbar link (`index.html`, `i18n.js`), synced `README.md` & `docs/SLIDES.md` (`v3.20.0`, `110+` tests), bumped `?v=3.20.0`, added `tests/test_phases_257_260.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 261–264 — Executive JSON Bundle (`GET /api/system/report`) & `v3.21.0` ✅
- [x] Added `GET /api/system/report` (`telemetry.py`, `demo-sim.js`) exporting `gridbalance_executive_report.json` (`overview`, `kpis`, `epdk_tariffs`, `solar_forecast`) plus **Report JSON** link (`index.html`, `i18n.js`), bumped `?v=3.21.0`, added `tests/test_phases_261_264.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 265–268 — 24h Combined EPDK/Solar/EV Curve (`GET /api/system/timeline`) & `v3.22.0` ✅
- [x] Added `GET /api/system/timeline` (`telemetry.py`, `demo-sim.js`) and **Timeline JSON** toolbar link (`index.html`, `i18n.js`), bumped `?v=3.22.0`, added `tests/test_phases_265_268.py`, verified `uv run pytest -v`, and pushed to `origin master`.

## Phase 101 — `v2.1.0` Full-Viewport Fluid UI, Demo Parity & OCPP Reset ✅
- [x] Fix `demo-sim.js` billing `costSavedTl` & `avg_throttle_latency_ms` parity (`v2.0.1`).
- [x] Make Overview, Chargers & Control, and Audit & Sessions full-viewport fluid across `390px`–`1920px+` (`v2.0.2`–`v2.1.0`).
- [x] Add bilingual `Reset` (`Sıfırla`) OCPP 1.6 button on EVSE cards wired to `POST /api/evse/{id}/reset`.

## Phase 269–272 — SRP Refactoring, API JSON Popover, Ruff + Mypy CI & `v3.23.0` ✅
- [x] Fixed date-dependent `upsert_session` collisions in `tests/test_phases_59_64.py` & `tests/test_phases_79_84.py` and fixed `costSavedTl: 0` reset in `demo-sim.js`.
- [x] Grouped 15 JSON links into the responsive **`API JSON ▾`** popover and wired live modal preview in `demo-sim.js` (0-404 static demo parity; `0` mobile horizontal overflow).
- [x] Extracted SRP modules `backend/telemetry_reporter.py`, `backend/routers/system.py`, `backend/routers/evse.py`, `frontend/demo-state.js`, and `frontend/controls.js` (all `.py`/`.js`/`.html` files `<= 442` lines).
- [x] Hardened exception catches, added `ruff` + `mypy` to `pyproject.toml` and `.github/workflows/ci.yml`, synced `README.md` & `docs/ARCHITECTURE.md`, and tagged **`v3.23.0`**.

## Phase 273–276 — Live SHA-256 Audit Badge, OCPP 2.0.1 Label & `?v=3.23.0` Sync ✅
- [x] Added `#audit-integrity-badge` (`index.html`, `audit.js`) polling `/api/audit/verify` every 4 s, updated OCPP protocol badge to `OCPP 1.6J / 2.0.1 · Call`, synced `?v=3.23.0` cache-busting across `index.html`, verified live `run_demo.py`, `ruff`, `mypy`, `pytest`, and pushed to `origin master`.

## Phase 277–280 — Zero-Ruff Repo, Interactive OCPP 2.0.1 Controls, Docs Sync & Playwright E2E (`v3.24.0`) ✅
- [x] Cleared all remaining `ruff check .` warnings across `tests/` and `scripts/generate_report.py` (`0` errors repo-wide).
- [x] Added `POST /api/evse/{id}/ocpp201/security-event` & `/ocpp201/transaction-event` (`evse.py`, `demo-sim.js`), wired `triggerOcpp2Security()` & `triggerOcpp2Tx()` buttons (`index.html`, `audit.js`, `i18n.js`).
- [x] Synced `README.md` & `docs/SLIDES.md` (`v3.24.0`, `125+` tests), bumped `?v=3.24.0`, added `tests/test_phases_277_280.py`, ran Playwright Chromium E2E (`GRIDBALANCE_BROWSER_E2E=1`), and pushed to `origin master`.

## Phase 281–284 — Animated 3-Phase Load Bars, Copy JSON Modal & Full Playwright E2E (`v3.25.0`) ✅
- [x] Added animated `#phase-l1-bar` / `#phase-l2-bar` / `#phase-l3-bar` (`index.html`, `app.js`, `styles.css`), one-click `#btn-copy-modal-json` (`copyModalJson()` in `audit.js`, `i18n.js`), expanded `tests/test_browser_e2e.py`, synced `README.md` & `docs/SLIDES.md` (`v3.25.0`, `130+` tests), bumped `?v=3.25.0`, added `tests/test_phases_281_284.py`, verified full CI checks, tagged `v3.25.0`, and pushed to `origin master`.

## Phase 285–288 — OCPP 2.0.1 GetVariables UI Control & Parity (`v3.26.0`) ✅
- [x] Added `POST /api/evse/{evse_id}/ocpp201/get-variables` (`backend/routers/evse.py`), interactive `btn_ocpp2_vars` (`triggerOcpp2Vars()` in `frontend/audit.js`, `frontend/index.html`, `frontend/i18n.js`), static GitHub Pages parity (`frontend/demo-sim.js`), Playwright E2E coverage (`tests/test_browser_e2e.py`), bumped `?v=3.26.0`, added `tests/test_phases_285_288.py`, verified full CI checks, and tagged `v3.26.0`.

## Phase 289–292 — OCPP 2.0.1 SetVariables & Full Docs Sync (`v3.27.0`) ✅
- [x] Added `POST /api/evse/{evse_id}/ocpp201/set-variables` with IEC 61851-1 (`6–32 A`) bounds validation (`backend/routers/evse.py`), interactive `btn_ocpp2_setvars` (`triggerOcpp2SetVars()` in `frontend/audit.js`, `frontend/index.html`, `frontend/i18n.js`), static demo parity (`frontend/demo-sim.js`), Playwright E2E coverage (`tests/test_browser_e2e.py`), synced print-report metadata, `README.md`, `docs/SLIDES.md`, and `?v=3.27.0`, added `tests/test_phases_289_292.py`, verified full CI checks, and tagged `v3.27.0`.

## Phase 293–296 — OCPP 2.0.1 NotifyReport, Clickable Frame Inspector & Sites JSON (`v3.28.0`) ✅
- [x] Added `POST /api/evse/{evse_id}/ocpp201/notify-report` (`backend/routers/evse.py`), interactive click-to-inspect OCPP frame modal (`inspectOcppLog()` in `frontend/audit.js`, `.ocpp-clickable` in `styles.css`), `btn_ocpp2_report` & `btn_sites_json` (`index.html`, `i18n.js`), static demo parity (`demo-sim.js`), Playwright E2E coverage (`tests/test_browser_e2e.py`), bumped `?v=3.28.0` and print meta, added `tests/test_phases_293_296.py`, verified full CI checks, and tagged `v3.28.0`.

## Phase 297–300 — OCPP 2.0.1 BootNotification & 300-Phase Endpoint Catalog Milestone (`v3.29.0`) ✅
- [x] Added `POST /api/evse/{evse_id}/ocpp201/boot-notification` (`backend/routers/evse.py`), interactive `btn_ocpp2_boot` (`triggerOcpp2Boot()` in `audit.js`, `index.html`, `i18n.js`), synced `/api/system/endpoints` catalog (`backend/routers/system.py` + `demo-sim.js`) with all 6 OCPP 2.0.1 & governance endpoints, synced header subtitle (`controls.js`), `README.md`, `docs/SLIDES.md`, `?v=3.29.0`, and Playwright E2E (`test_browser_e2e.py`), added `tests/test_phases_297_300.py`, verified full CI checks, and tagged `v3.29.0`.

## Phase 301–304 — WebSocket OCPP 2.0.1 Parity & Multi-EVSE Console Selector (`v3.30.0`) ✅
- [x] Added OCPP 2.0.1 `SetVariables` (`6–32 A` IEC 61851-1 enforcement) and `NotifyReport` handlers to `backend/ocpp_ws.py`, added `#ocpp-evse-select` (`EVSE-1`–`EVSE-4`) target selector in OCPP Live Console (`index.html`, `audit.js` `getOcppTargetEvse()`, `i18n.js`), expanded Playwright E2E (`test_browser_e2e.py`) to target `evse-2`, synced docs & `?v=3.30.0`, added `tests/test_phases_301_304.py`, verified full CI checks, and tagged `v3.30.0`.

## Phase 305–308 — OCPP 2.0.1 Heartbeat & EVSE Card Console Quick-Switch (`v3.31.0`) ✅
- [x] Added `POST /api/evse/{evse_id}/ocpp201/heartbeat` (`backend/routers/evse.py`) updating `last_seen` LWT watchdog & OCPP logs, added EVSE-card `2.0.1` quick-switch button (`openOcppConsole()` in `app.js` / `audit.js`), `btn_ocpp2_hb` (`index.html`, `i18n.js`), static demo & catalog sync (`demo-sim.js`, `system.py`), Playwright E2E coverage (`test_browser_e2e.py`), added `tests/test_phases_305_308.py`, verified full CI checks, and tagged `v3.31.0`.

## Phase 309–312 — OCPP 2.0.1 Device Model Inspector & Architecture Report Sync (`v3.32.0`) ✅
- [x] Added `GET /api/evse/{evse_id}/ocpp201` (`backend/routers/evse.py`) exposing live OCPP 2.0.1 Device Model variables, wired `btn_ocpp2_model` (`inspectOcpp2Model()` in `audit.js`, `index.html`, `i18n.js`), synced static demo & catalog (`demo-sim.js`, `system.py`), refreshed `docs/ARCHITECTURE.md` and `docs/FINAL_REPORT.md` to `v3.32.0`, expanded Playwright E2E (`test_browser_e2e.py`), added `tests/test_phases_309_312.py`, verified full CI checks, and tagged `v3.32.0`.

## Phase 313–316 — OCPP 2.0.1 StatusNotification, Action Toast & Demo Docs Sync (`v3.33.0`) ✅
- [x] Added `POST /api/evse/{evse_id}/ocpp201/status-notification` (`backend/routers/evse.py`), interactive `btn_ocpp2_status` (`triggerOcpp2Status()`) + accessible live `#action-toast` notifications (`audit.js`, `styles.css`, `index.html`, `i18n.js`), static demo & catalog sync (`demo-sim.js`, `system.py`), refreshed `docs/DEMO_GUIDE.md` (removed stale Light/Dark note) & `docs/DEMO_SCRIPT.md`, expanded Playwright E2E (`test_browser_e2e.py`), added `tests/test_phases_313_316.py`, verified full CI checks, and tagged `v3.33.0`.

## Phase 317–320 — Expanded 13-Model EV Catalog & Custom EV Modal (`v3.43.0`) ✅
- [x] Expanded `GET /api/fleet/profiles` (`backend/routers/telemetry.py` + `demo-sim.js`) with a 13-vehicle EV catalog (`Togg T10X`, `Tesla Model 3/Y`, `Renault Zoe/Megane E-Tech`, `BYD Atto 3`, `Hyundai Ioniq 5/6`, `Kia EV6`, `Volvo EX30`, `VW ID.4 Pro`, `BMW iX1`, `MG4 Electric`), wired dynamic catalog + `+ Custom EV (kWh)...` modal (`#custom-ev-modal` in `index.html`, `controls.js`, `app.js`), expanded Playwright E2E (`test_browser_e2e.py`), and added `tests/test_ev_catalog_custom.py`.

## Phase 321 — Explainable AI Ops Agent Engine (`backend/ai_agent.py`) ✅
- [x] Added `AIOpsAgent` (perceive → reason → act) with `off / shadow / auto` autonomy, cached ranked insights, decision audit log, and optional OpenAI-compatible narration (`GRIDBALANCE_LLM_BASE_URL`).
- [x] Extracted 10 deterministic rules into `backend/agent_rules.py` (voltage sag/swell, thermal guard, 5-min congestion look-ahead, 3-phase imbalance, tariff-aware BESS peak shaving, solar capture, cap release, off-peak SoC priority, offline recovery) each returning severity, confidence, evidence, and impact estimate.

## Phase 322 — Guardrailed Action Executor & Fleet-Cap Lever (`backend/agent_actions.py`) ✅
- [x] Added whitelisted `apply_action` mutations (`set_fleet_cap`, `clear_fleet_cap`, `set_bess_discharge`, `enable_auto_bess`, `enable_auto_thermal`, `rebalance_phases`, `set_mode`, `reset_evse`) hard-clamped to IEC 61851-1 `6–32 A`, `<= 99 A` feeder and `20 A` BESS bounds.
- [x] Added `ControlCoreState.agent_cap_a` honoured by the 2 s allocator, plus `agent_mode` / `agent_cap_a` / `agent_insights` in `SystemSnapshot` so the WebSocket stream carries live agent state.

## Phase 323 — Agent REST Surface, Web UI Panel & GitHub Pages Parity (`v3.44.0`) ✅
- [x] Added `backend/routers/agent.py` (`GET /api/agent/status`, `POST /api/agent/run`, `POST /api/agent/apply`, `POST /api/agent/autonomy`, `POST /api/agent/cap`, `GET|DELETE /api/agent/log`) and registered the router + endpoint catalog.
- [x] Added Overview `#ai-agent-strip` and Chargers `#ai-agent-card` (`frontend/agent.js`, `styles.css`), bilingual `i18n.js` keys, and static-demo parity via `frontend/agent-rules.js` + `frontend/agent-demo.js` (`demo-sim.js` snapshot & fetch interception).

## Phase 324 — Test Suite (`tests/test_phases_321_324.py`), Docs Sync & `v3.44.0` ✅
- [x] Added tests for congestion look-ahead autonomy, safety-envelope clamping, Healthy/Sag/Offline rules, the full `/api/agent/*` surface, and UI/demo parity (`node --check`).
- [x] Verified `uv run pytest -q` (**156 passed, 1 skipped**), `ruff check backend/ tests/`, `mypy backend`, synced `README.md`, `docs/SLIDES.md`, `docs/FINAL_REPORT.md`, `docs/DEMO_SCRIPT.md`,   bumped `?v=3.44.0`, and pushed to `origin master`.

## Phase 325 — Read-Only What-If Sandbox (`backend/whatif_engine.py`) ✅
- [x] Added `simulate(core, scenario)` which deep-copies the live state, re-runs the allocator for `cap_a`, `bess_discharge_a`, `allocation_mode` and optional phase rebalance, and returns `before` / `after` / `delta` / `per_evse` / feasibility verdict with explanatory notes — live state is never mutated.
- [x] Exposed `POST /api/agent/whatif` with IEC `6–32 A` and `<= 99 A` scenario clamping.

## Phase 326 — Outcome Memory & Self-Calibrating Confidence (`backend/agent_memory.py`, `backend/agent_outcomes_db.py`) ✅
- [x] Added migration `004_agent_outcomes` and `agent_outcomes` table with `log_agent_outcome`, `agent_outcome_stats`, `list_agent_outcomes`, `clear_agent_outcomes`.
- [x] Every executed agent action now records its measured before/after headroom, managed current and cost, and `calibrate()` shrinks rule confidence toward the measured success rate (`base_confidence` preserved).
- [x] Exposed `GET|DELETE /api/agent/memory` and `memory` in `GET /api/agent/status`.

## Phase 327 — Natural-Language Ops Copilot (`backend/agent_copilot.py`) ✅
- [x] Added deterministic bilingual (EN/TR) intent router covering status, explain, cost, safety, forecast, BESS/solar, offline and EVSE queries, plus `cap the feeder at N A` what-if actions.
- [x] Exposed `POST /api/agent/ask` returning `intent`, evidence-backed `answer`, `facts`, `references` and follow-up `suggestions`; optional LLM polishing stays non-blocking.

## Phase 328 — Agent Lab UI, Static-Demo Parity & `v3.45.0` ✅
- [x] Added `#agent-whatif-lab` (cap/BESS sliders, dispatch mode, phase rebalance, per-EVSE simulation table), `#agent-copilot-form` with suggestion chips, and `#agent-memory-list` outcome history in the Chargers & Control agent card (`index.html`, `agent-lab.js`, `agent-copilot.js`, `styles.css`, `i18n.js`).
- [x] Mirrored what-if, copilot and memory routes in `frontend/agent-demo.js` / `demo-sim.js`; added `tests/test_phases_325_328.py` including Turkish copilot routing, expanded Playwright E2E (`test_browser_e2e.py`) to the Agent Lab, verified `uv run pytest -q` (**164 passed, 1 skipped**) plus `GRIDBALANCE_BROWSER_E2E=1`, `ruff`, `mypy backend`, synced docs, bumped `?v=3.45.0`, and pushed to `origin master`.

## Phase 329 — Outcome Memory History, Clear Action & Architecture Sync ✅
- [x] Rendered the last five persisted outcomes (rule, success mark, headroom delta, action kind) in `#agent-memory-list` and added the missing **Clear memory** control for the existing `DELETE /api/agent/memory` route (`frontend/agent-lab.js`, `index.html`, `styles.css`).
- [x] Added an **Apply fleet cap** action to feasible what-if results wired to `POST /api/agent/cap` (with static-demo parity), closing the simulate → apply loop.
- [x] Added bilingual `agent_memory_clear` / `agent_memory_cleared` / `agent_memory_clear_fail` / `agent_memory_recent` / `agent_whatif_apply` labels, extended the parity and Playwright E2E assertions, and documented the Agent Lab, its math and module layout in `docs/ARCHITECTURE.md` (`v3.45.0`).

## Phase 330 — Production Hardening: Fail-Closed Auth, Readiness & `v3.46.0` ✅
- [x] Added `backend/settings.py` and `GRIDBALANCE_ENV=production` startup validation: explicit RBAC key, `GRIDBALANCE_JWT_SECRET` and non-wildcard CORS origins are mandatory; unauthenticated REST and `/ws` access is rejected instead of defaulting to admin.
- [x] Added `GET /api/health/ready` (DB `SELECT 1` + MQTT, `503` when unhealthy), a single `shared/config.APP_VERSION` used by FastAPI/OpenAPI, health, summary, benchmark and the endpoint catalog, and graceful control-loop shutdown.
- [x] Hardened the container (unprivileged user, no `uv` at runtime, `HEALTHCHECK`), added compose restart/healthcheck and env-overridable keys, committed `.env.example` while git-ignoring `.env`, documented production deployment, and added `tests/test_production_hardening.py` (**170 passed, 1 skipped**).

## Phase 331 — Remaining Production Risks: Read Auth & Shared Rate Limits ✅
- [x] Added a production HTTP middleware that requires an authenticated identity (bearer or `X-API-Key`, any role) on every `/api/*` route except health and login, and credentials on `/ocpp/{evse}` WebSocket streams; the frontend already forwards bearer/API-key headers and now uses the token for `/ws` too.
- [x] Replaced the process-local rate limiter with the database-backed `rate_limit_windows` table (migration `005_rate_limit_windows`, atomic upsert, `X-Forwarded-For` support), so multiple workers share one quota; the in-memory window remains as fallback.
- [x] Added cross-worker rate-limit and production read-auth tests, synced static-demo migrations, docs and `.env.example`, and extended CI with a Docker job that builds the image, smoke-tests `/api/health`, and asserts production mode refuses to start without secrets.
- [x] Verified `uv run pytest -q` (**172 passed, 1 skipped**), `ruff`, `mypy backend`, and pushed to `origin master`.

## Phase 332 — History Retention & Single-Controller Guard ✅
- [x] Added `backend/retention_db.py` and an hourly background task pruning telemetry (`7 d`), completed sessions (`365 d`) and agent outcomes (`90 d`), configurable via `GRIDBALANCE_RETENTION_*_DAYS` (`0` disables); running sessions and the SHA-256 audit chain are preserved.
- [x] Added a startup warning when `WEB_CONCURRENCY`/`UVICORN_WORKERS` exceeds 1, because each worker would run its own 2 s control loop and MQTT client; documented the single-controller deployment rule.
- [x] Added retention tests (expired vs fresh rows, running sessions kept, `0` = no-op), synced docs/`.env.example`, verified `uv run pytest -q` (**173 passed, 1 skipped**), `ruff`, and `mypy backend`.

## Phase 333 — Startup & Readiness Reliability Hardening ✅
- [x] Production now aborts startup when a configured `DATABASE_URL` is unreachable instead of silently falling back to local SQLite; development keeps the fallback.
- [x] `/api/health/ready` now also verifies control-loop freshness (`<= 6 s`, `15 s` startup grace) so a stalled dispatch loop fails readiness even when DB/MQTT answer.
- [x] `/docs`, `/redoc` and `/openapi.json` are disabled in production unless `GRIDBALANCE_ENABLE_DOCS=1`; added tests for stale-loop readiness, DB fail-fast and docs policy (**175 passed, 1 skipped**).

## Phase 334 — Request IDs & Structured Logging ✅
- [x] Added response `X-Request-ID` propagation (incoming IDs sanitized/echoed, otherwise generated) plus structured access logs with method, path, status, duration and client.
- [x] Added `backend/logging_config.py` with an opt-in JSON-lines formatter (`GRIDBALANCE_LOG_JSON=1`) for log shippers, documented in README/ARCHITECTURE/`.env.example`, and added request-id/JSON-log tests (**177 passed, 1 skipped**).

## Phase 335 — Verified Database Backups ✅
- [x] Added `backend/backup.py`: SQLite online backup with `PRAGMA integrity_check`, PostgreSQL `pg_dump --format=custom`, and optional gzip; added the `scripts/backup_db.py` CLI and documented restore steps in the README.
- [x] Added backup tests (integrity, row preservation, gzip round-trip, missing source) — verified `uv run pytest -q` (**180 passed, 1 skipped**), `ruff`, and `mypy backend`.

## Phase 336 — Scheduled Backups, Security Headers & `v3.47.0` ✅
- [x] Added timestamped, integrity-checked automatic backups: `backend/backup.py::scheduled_backup` writes into `GRIDBALANCE_BACKUP_DIR` (gzip via `GRIDBALANCE_BACKUP_GZIP`), rotates to the newest `GRIDBALANCE_BACKUP_KEEP`, and a background task repeats every `GRIDBALANCE_BACKUP_INTERVAL_HOURS` (`0` disables the schedule).
- [x] Added admin-only `POST /api/system/backup` (on-demand backup, audit alert, metadata response) and `GET /api/system/backups` (configured directory, retention and retained archive inventory); both appear in the endpoint catalog.
- [x] Added response hardening middleware (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, production HSTS) and extended the production read-authentication guard to `/metrics`.
- [x] Added `tests/test_ops_backup_and_security.py` (rotation, scheduled archive, on-demand endpoint, unconfigured directory, headers, metrics auth), bumped `APP_VERSION` and frontend asset versions to `3.47.0`, and synced README/ARCHITECTURE/SLIDES/FINAL_REPORT/`.env.example`.
- [x] Verified `uv run pytest -q` (**186 passed, 1 skipped**), `ruff`, and `mypy backend`.

## Phase 337 — Operational Metrics, Alert Rules & `v3.48.0` ✅
- [x] Extended `format_prometheus_metrics` with operational gauges: `gridbalance_up`, `_database_up`, `_mqtt_connected`, `_control_loop_age_seconds`, `_uptime_seconds`, `_total_cycles`, `_active_evses`, feeder limit/effective limit, and backup configured/age/count/interval.
- [x] Added `infra/monitoring/alerts.yml` (target/DB/MQTT/loop/feeder/headroom/exceedance/backup alerts) plus a feeder-utilization recording rule, and wired `rule_files` into `prometheus.yml` with a template for authenticated production scrapes.
- [x] Mounted the alert rules and provisioned Grafana's Prometheus datasource + dashboard in `docker-compose.monitoring.yml`; expanded `grafana-dashboard.json` with loop-age, MQTT, database and backup panels and a fixed grid layout.
- [x] Added `tests/test_ops_alerting.py` (metric series with/without backup directory, alert rule coverage and metric-reference validation, compose/prometheus/Grafana wiring) and bumped `APP_VERSION`/asset versions to `3.48.0`.
- [x] Verified `uv run pytest -q`, `uv run ruff check backend tests shared`, and `uv run mypy backend`.

## Phase 338 — Alertmanager Routing & `v3.49.0` ✅
- [x] Added `infra/monitoring/alertmanager.yml`: severity-based routing (critical repeat `1h`, grouped warnings `4h`), a critical-inhibits-warning rule, and a template-rendered Slack receiver.
- [x] Wired Prometheus `alerting.alertmanagers` to `alertmanager:9093` and added the `alertmanager` service (config mount, `alertmanager-entrypoint.sh` environment rendering, persistent `alertmanager-data` volume) to `docker-compose.monitoring.yml`.
- [x] Documented `GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL` / `GRIDBALANCE_ALERT_SLACK_CHANNEL` in `.env.example` and the README, with the UI-only fallback when no webhook is set.
- [x] Extended `tests/test_ops_alerting.py` with routing/receiver and Prometheus→Alertmanager wiring tests, and bumped `APP_VERSION`/asset versions to `3.49.0`.
- [x] Verified `uv run pytest -q`, `uv run ruff check backend tests shared`, and `uv run mypy backend`.

## Phase 339 — Offsite (S3-Compatible) Backup Mirror & `v3.50.0` ✅
- [x] Added `GRIDBALANCE_BACKUP_S3_BUCKET|ENDPOINT_URL|REGION|ACCESS_KEY_ID|SECRET_ACCESS_KEY|PREFIX` settings and `upload_backup` / `offsite_backup` in `backend/backup.py`.
- [x] Exposed admin-only `POST /api/system/backup/offsite` (aliases `/s3`, `/sync`) and `POST /api/system/backup/upload`, and mirrored every retained archive after the scheduled backup task.
- [x] Documented the S3 variables in `.env.example` and the README, and bumped `APP_VERSION` to `3.50.0`.

## Phase 340 — CI/CD Pipelines: Docker Smoke, Security Scan, Release & Dependency Review ✅
- [x] Extended `.github/workflows/ci.yml` with a Docker build + production smoke job (unprivileged image, `/api/health` answers, production refuses to start without secrets) and the monitoring overlay smoke test.
- [x] Added `.github/workflows/dependency-review.yml` (fails PRs that introduce vulnerable dependencies) and `.github/workflows/release.yml` (builds and publishes tagged releases from `v*` tags).

## Phase 341 — Database-Backed Leader Election (`v3.51.0`) ✅
- [x] Added `backend/leader_election.py` + `backend/leader_store.py`: a shared-database lease with a single-host `flock` fallback that decides which replica owns the 2 s control loop, MQTT client, retention and backup tasks.
- [x] Added `backend/routers/leader.py` (`GET /api/leader`, `POST /api/leader/acquire|release`) and wired the lifespan to acquire on startup and release on shutdown, so followers serve the read-only API.
- [x] Added `GRIDBALANCE_LEADER_ELECTION` / `GRIDBALANCE_LEADER_LEASE_SECONDS` settings, leader tests in `tests/test_production_hardening.py`, and README/`.env.example` documentation.

## Phase 342 — Verified Restore Drill (`v3.52.0`) ✅
- [x] Added `restore_sqlite_backup` / `restore_postgres_backup` / `restore_database` in `backend/backup.py` (integrity check before swapping, gzip aware).
- [x] Added the `scripts/restore_db.py` CLI and admin-only `POST /api/system/restore` (`backend/routers/restore.py`), plus restore-drill coverage in `tests/test_backup.py`.

## Phase 343 — Versioned Migration Rollback (`v3.53.0`) ✅
- [x] Added `backend/migration_store.py` with `list_migrations`, `rollback_to_version`, `rollback_migration`, `migrate_down` and `reset_migrations` over the tracked schema history.
- [x] Exposed admin-only `POST /api/schema/rollback` (`backend/routers/migrations.py`) and documented the rollback procedure in the README and `docs/ARCHITECTURE.md`.

## Phase 344 — SHA-256 Backup Checksums (`v3.54.0`) ✅
- [x] Added `backup_checksum` / `sha256_file` / `verify_backup_checksum` and recorded a SHA-256 digest in every scheduled, on-demand and offsite archive's metadata.
- [x] Restore paths verify the digest before touching the live database; checksum round-trip and tamper detection covered by tests.

## Phase 345 — ML Base-Load Forecaster & Cost-Aware Predictive Plan (`v3.55.0`) ✅
- [x] Added `backend/ml_forecaster.py`: ridge regression over 24 h Fourier features (3 harmonics, `λ = 0.5`) plus a decaying live-offset correction (`τ = 3 h`), served from `data/ml_baseload_model.json`; leave-one-dataset-out validation beats persistence at every horizon (hybrid MAE `10.94 A` vs `16.70 A` at 12 h).
- [x] Added `backend/smart_planner.py`: a 48-slot planner that places each vehicle's remaining kWh in the cheapest EPDK ToU windows while respecting IEC 61851-1 `6–32 A`, the `<= 99 A` feeder headroom, PV/BESS contributions and departure windows; returns planned vs `asap` cost, per-EVSE schedule and feasibility.
- [x] Added `backend/routers/ai.py` (`GET /api/ai/model|forecast|plan`, `window = asis | overnight | <hours>`) registered in `backend/main.py` and the `/api/system/endpoints` catalog.
- [x] Added the **AI Planner** tab (`frontend/ai-view.js`, `ai-planner.js`, `ai-model.js`, `ai-planner.css`) with the 24 h plan chart, per-vehicle table, model card and bilingual labels, plus static GitHub Pages parity in `frontend/demo-sim.js`.
- [x] Added `tests/test_ai_planner.py` (forecaster accuracy, planner feasibility, spot-price override, window validation, endpoint surface, UI wiring) and `scripts/train_baseload_model.py` for reproducible retraining.

## Phase 346 — Version/Docs Sync, Release Prep & `v3.55.0` ✅
- [x] Bumped `APP_VERSION`, the frontend asset query strings and the print-report header to `v3.55.0`, and replaced every hard-coded version assertion in the test suite with `shared.config.APP_VERSION`.
- [x] Synced `PLAN.md` with Phases 339–346 (the operations wave had shipped as `v3.50.0`–`v3.54.0` without plan entries).
- [x] Documented the AI Planner and the `backend/ml_forecaster.py` + `backend/smart_planner.py` + `backend/routers/ai.py` module map in `README.md`, `docs/ARCHITECTURE.md` and `docs/FINAL_REPORT.md`, and refreshed `docs/SLIDES.md` (new Slide 6c, `209` tests).
- [x] Verified `uv run pytest -q` (**209 passed, 2 skipped**), `ruff`, `mypy backend`, `node --check` and the Playwright Chromium E2E run.

## Phase 347 — Agent Look-Ahead Rules, Copilot `plan` Intent & Model Governance (`v3.55.0`) ✅
- [x] `backend/ai_agent.py` now builds a compact predictive-schedule summary (`_plan_summary`) into the reasoning context, and `backend/agent_rules.py` gained `R11-plan-infeasible` (warning + one-click SoC-Priority action when a departure cannot be met) and `R12-plan-savings` (`>= 10%` waiting saving at a non-off-peak tariff). Both are advisory evidence, so the `6–32 A` / `<= 99 A` guardrails are unchanged.
- [x] `backend/agent_copilot.py` routes a bilingual `plan` intent ("When should the EVs charge overnight?", "gece boyu şarj planı") through `smart_planner.build_plan`, answering with planned vs immediate cost, peak and feasibility; `frontend/agent-copilot.js` mirrors the intent, and `frontend/agent-rules.js` / `frontend/demo-sim.js` mirror the rules for the static demo.
- [x] Model governance: `scripts/train_baseload_model.py` exposes `build_model()` (deterministic, no timestamps) and records a SHA-256 digest of the training samples; `tests/test_ai_planner.py` regenerates the artefact and fails if the committed JSON/JS drifts from the script.

## Phase 348 — AI Plan Metrics, Prometheus Alerts & AI-Tab E2E (`v3.55.0`) ✅
- [x] `backend/telemetry_reporter.py` exports `gridbalance_ai_plan_*` (vehicles planned, planned/asap cost, savings TL/%, peak scheduled amps, feasibility, shortfall) and `gridbalance_ai_model_mae_a{predictor}` from the model card, guarded so a planner or model failure never breaks scraping.
- [x] `infra/monitoring/alerts.yml` gained `GridBalanceAIPlanInfeasible`, `GridBalanceAIPlanOverFeeder` and `GridBalanceAIModelDegraded`; `infra/monitoring/grafana-dashboard.json` gained AI savings, planned-peak and model-MAE panels (unique ids, 12 panels total).
- [x] `tests/test_ops_alerting.py` checks the AI gauges against a loaded and an idle fleet and normalises label sets when verifying that every rule references an exported metric; `tests/test_browser_e2e.py` exercises the AI Planner tab (stats, chart, 3-row model card, per-vehicle badges, `asis` what-if) and asserts zero horizontal overflow on `390x844`.

## Phase 349 — Submission Pipeline Sync: AI Category, Live Test Totals & 4-View Copy ✅
- [x] Finished the submission-asset sync that had been started but left uncommitted: `scripts/submission_stats.py` now has the `AI Planner & ML forecast` category, and `scripts/submission_assets.py` / `scripts/submission_report_html.py` / `scripts/protocol_diagram_html.py` read the real test total instead of a hard-coded `152`.
- [x] Removed the remaining hard-coded `152` test counts and `v3.43.3` release tags from `scripts/submission_sunum_pdf.py`, `scripts/build_submission.py` and `scripts/update_final_presentation.py`; they now take the total from `submission_stats.category_counts()` and the version from `shared.config.APP_VERSION` (`v3.55.0`, `211` collected tests).
- [x] Updated the stale `3-View` console wording to `4-View` (Overview, Chargers & Control, AI Planner, Audit) in the report and presentation builders.
- [x] Verified `uv run pytest -q` (**209 passed, 2 skipped**), `ruff check scripts` (only the 9 pre-existing findings), and rendered the report PDF, the presenter-script PDF and the protocol diagram from the new templates.

## Phase 350 — Deliverables Rebuilt for `v3.55.0` ✅
- [x] Added the `deliverables` optional-dependency group (`matplotlib`, `python-pptx`, `pillow`, `defusedxml`) so `scripts/build_submission.py` runs with `uv sync --all-extras` and no manual installs.
- [x] Rebuilt `deliverables/GridBalance-IoT_Final_Report.pdf`, `GridBalance-IoT_Final_Presentation.pptx`, `GridBalance-IoT_COM473_Submission.zip` and `sunum.pdf`; the PDFs now show `v3.55.0`, `211 / 211` tests and the `AI Planner & ML forecast` group.

## Phase 351 — Hand-In Folder Kept In Sync With the ZIP ✅
- [x] `scripts/build_submission.py` now copies the fresh report and deck into `deliverables/GridBalance-IoT_COM473_Submission/` and deletes leftover `~$` lock files, so the unzipped hand-in folder always matches the ZIP.
- [x] Refreshed the folder (both files byte-identical to the ZIP entries) and removed the stale `~$GridBalance-IoT_Final_Presentation.pptx` lock file from the repo.

## Phase 352 — Presenter Script Matches the 13-Slide Deck & Honest Test Wording ✅
- [x] Removed the duplicate final entry from `scripts/submission_sunum_pdf.py`: the presenter script now has one card per deck slide (`SLIDE 13 / 13`), the missing 14th thumbnail is gone, and the split/header text says `13-slide`.
- [x] Fixed the console slide script to say four views (was three) and dropped the inaccurate "zero skipped cases" claim from the report and `docs/FINAL_REPORT.md`; the text now names the two environment-gated checks (`GRIDBALANCE_DOCKER_E2E=1`, `GRIDBALANCE_BROWSER_E2E=1`).
- [x] Changed the Figure 3 x-axis label from "211 collected, 211 passed" to "211 collected" (actual run: `209 passed, 2 skipped`).
- [x] Reviewed all 8 report pages and all 5 `sunum.pdf` pages as images; rebuilt the deliverables and pushed.

## Phase 353 — Zero Ruff Findings Across the Scripts Package ✅
- [x] `scripts/submission_assets.py` no longer builds the logo HTML with an f-string that contains backslash escapes; the scaled SVG is computed first, so the file also parses on Python 3.11 (`requires-python = ">=3.11"`), not only on 3.12+.
- [x] Fixed the unsorted lazy-import block in `_render_logo_png` (`I001`) and marked the three post-`sys.path.insert` imports in `scripts/build_submission.py` with `# noqa: E402`.
- [x] `uv run ruff check scripts backend tests shared` now reports **All checks passed** (was 9 findings); rebuilt the deliverables and verified `uv run pytest -q` (**209 passed, 2 skipped**).

## Phase 354 — Agent Brain Upgrade: Session Memory, Guardrailed Chat Actions & Honest Learning ✅
- [x] New `backend/agent_intent.py` replaces the first-match keyword router with specificity-weighted intent scoring, entity bonuses, and a bounded/TTL session store (`Session`, `SessionStore`). Memory now fills gaps only: a question with its own keywords never inherits the previous subject, so `"neden bu öneriliyor?"` stays `explain` after a charger question.
- [x] `backend/agent_copilot.py` answers follow-ups ("what about it?", "peki 60 A?") from the last turn, and gains `apply`/`dismiss` intents. Chat can only mutate the site when the caller passes `allow_actions=true`; the action then runs through the same `agent_actions` guardrails, so `6–32 A` per EVSE and `<= 99 A` on the feeder still hold.
- [x] `backend/agent_memory.py` now scores each outcome on headroom gain **and** saved TL/h (`quality_score`, ±5 pp confidence), and operator dismissals are stored as failed observations via the new `AIOpsAgent.dismiss()` + `POST /api/agent/dismiss`.
- [x] New `backend/agent_narration.py` runs the optional LLM in a single worker with a 30 s TTL cache, so the 2 s control loop never waits on the network, and rejects any rewrite whose numbers do not already exist in the telemetry payload.
- [x] `backend/agent_rules.py` exposes `AgentThresholds`/`THRESHOLDS` (defaults identical to the old constants) and `collect_near_misses()`, which reports rules that stayed silent but were within 15% of firing; the copilot status answer and `/api/agent/status` now surface them.
- [x] Frontend mirror `frontend/agent-copilot.js` gains the same scoring, session follow-ups, and read-only apply/dismiss previews; `node --check` passes.
- [x] New `tests/test_agent_copilot_memory.py` (12 tests) covers follow-ups, the confirmation gate, guardrail bounds, dismissal learning, quality score, near misses, injectable thresholds, non-blocking narration, and the number guard. Full run: `221 passed, 2 skipped`; `ruff` and `mypy` clean.

## Phase 355 — Apply / Dismiss Buttons in the Agent Lab ✅
- [x] Every insight card in `frontend/agent.js` now carries a **Dismiss** button next to its bound action, wired to `POST /api/agent/dismiss`; `dismissAgentInsight()` reports the toast, refreshes the outcome memory and the decision log.
- [x] `frontend/agent-lab.js` renders **Apply** / **Dismiss** under a copilot answer that names an insight, and hides them for informational insights (`has_action: false`) so the operator never presses a dead button.
- [x] The static demo keeps parity: `frontend/agent-demo.js` answers `/api/agent/dismiss` with the same failed-outcome record, and `frontend/agent-copilot.js` keeps one default session so follow-up questions work on GitHub Pages too.
- [x] New strings `agent_apply_btn`, `agent_dismiss_btn`, `agent_dismissed`, `agent_dismiss_fail` exist in English and Turkish; `.agent-insight-actions`, `.agent-copilot-actions`, `.agent-dismiss-btn` styles wrap to two columns on `<= 640 px`.
- [x] Verified in a real browser (1600×1000): the copilot answer showed `Apply` / `Dismiss`, and the insight card showed `Soft reset evse-1` / `Dismiss`.

## Phase 356 — Agent Learning on the Monitoring Stack ✅
- [x] `GET /metrics` now exports the agent's near-miss trace (`gridbalance_agent_near_misses`, `gridbalance_agent_near_miss_gap{rule,metric}`) and its learning score (`gridbalance_agent_rule_quality{rule}`, `_samples`, `_success_rate`) plus always-present aggregates (`_quality_min`, `_samples_max`, `gridbalance_agent_outcomes_total`), so a fresh control core still answers every scrape.
- [x] `agent_memory.summarise()` reports the multi-objective `quality` per rule, so the REST memory payload, the UI and Prometheus all read the same number.
- [x] `infra/monitoring/alerts.yml` gained `GridBalanceAgentRuleDegraded` (worst rule quality `< -0.25` after 3 outcomes) and `GridBalanceAgentNearMissCluster` (`>= 2` rules near a threshold); both reference only always-exported series, so the existing "every alert metric is exported" test still holds.
- [x] `infra/monitoring/grafana-dashboard.json` gained panel 13 (rule-quality bar gauge, red below -0.25) and panel 14 (near-miss stat), 14 panels total with unique ids.
- [x] New tests cover the exported series and the monitoring assets; full run `224 passed, 2 skipped`, ruff clean.

## Phase 357 — Live LLM Narration Verified & Number Guard Hardened ✅
- [x] Ran `scripts/verify_llm_narration.py` against a real, keyless OpenAI-compatible endpoint and got exit `0`: `status: ok`, `numbers: all supported by telemetry`, `guard: rejects fabricated numbers`, `polish #: kept the numbers`.
- [x] The agent now tells the model which numbers it may use (`_prompt_content` / `allowed_numbers` in `backend/agent_narration.py`) and `NARRATION_PROMPT` forbids inventing, converting or rounding a number, so a correct sentence is no longer dropped for a missing hint.
- [x] Fixed a real defect in the guard: `numbers_supported()` ignored numbers inside plain text, so `polish_answer()` always returned `None`. Text payloads are now scanned with `include_strings=True`, while identifiers in a telemetry payload stay excluded, so `BESS at 80% SoC` is still rejected.
- [x] `_chat()` treats an empty `content` as a failure (reasoning-only models spend the token budget before writing), and sends `Authorization` only when `GRIDBALANCE_LLM_API_KEY` is set, so anonymous endpoints work.
- [x] The request timeout is tunable (`GRIDBALANCE_LLM_TIMEOUT_S`, default `2.5`) for slow public endpoints; the verification script waits out the usual one-reply-per-45 s anonymous limit instead of failing.
- [x] New test covers the text/identifier split of the number guard. Full run: `225 passed, 2 skipped`; `ruff` and `mypy` clean.

## Phase 358 — Legacy Session Rows No Longer Crash the Session List ✅
- [x] `TelemetryDatabase.list_sessions()` called `round()` directly on `energy_kwh`, `cost_tl` and `peak_current_a`, so a legacy row with `NULL` in one of those columns raised `TypeError: type NoneType doesn't define __round__ method` and took the whole list (and the sessions API) down.
- [x] New `_rounded(value, digits)` helper keeps `None` as `None` and rounds real numbers; the three fields now go through it.
- [x] New test builds an old-style table without `NOT NULL` and asserts the listing returns `None` values; the same input reproduces the reported `TypeError` with the old `round()` call. Full run `226 passed, 2 skipped`; ruff and mypy clean.

## Phase 359 — 24-Hour Agent Simulation: Two Real Defects Found and Fixed ✅
- [x] New `scripts/simulate_agent_day.py` runs the whole control core in memory for 24 h (288 steps of 5 min, 4 chargers, 12 vehicles, evening peak and two-hourly building-load spikes) and reports safety, applied actions and what the outcome memory learned.
- [x] The day is safe: **0 violations**, peak feeder `99.0 A` against the `99.0 A` limit, 12 of 12 vehicles served.
- [x] Fixed defect 1: `R4-congestion` recommended a fleet cap equal to the live envelope (it fired with `target_cap = 99.0` while the limit was already `99.0`), so the action was a no-op with a dead **Apply** button. The rule now checks `target_cap < eff_limit - 0.1`; otherwise it stays advice only and points to load shifting. `frontend/agent-rules.js` mirrors the same gate.
- [x] Fixed defect 2: the outcome score punished a fleet cap. A cap lowers the envelope, so raw headroom fell even when the action was correct. `_outcome_quality()` now adds the lost envelope back (the same basis the success test already used), so a neutral action scores `0.00` instead of a negative number.
- [x] Learning is visible after the day: `R4-congestion` n=4, 75% success, confidence shifts **-0.090**; `R6-bess-peak-shave` n=1, 100% success, **+15.0 A** headroom gain.
- [x] Two new tests cover the no-op cap gate and the envelope-aware score. Full run `228 passed, 2 skipped`; ruff and mypy clean.

## Phase 360 — Release v3.56.0 and Honest Test Counts in the Deliverables ✅
- [x] `APP_VERSION` moved to `3.56.0`; every cache-busting `?v=` in `frontend/index.html`, the printable report header and the static demo's `/api/system/endpoints` answer now carry the same tag, so the version test still passes.
- [x] The build pipeline reported `230/230` because it counted *collected* tests. `scripts/submission_stats.run_summary()` now runs the suite once and returns collected/passed/skipped, and the PDF, the PPTX (slides 1, 4, 13) and `sunum.pdf` read `228 / 230 passing (2 gated)` instead.
- [x] Rebuilt `GridBalance-IoT_Final_Report.pdf` (2441 KB), `GridBalance-IoT_Final_Presentation.pptx` (2156 KB), `GridBalance-IoT_COM473_Submission.zip` (4309 KB) and `sunum.pdf` (1429 KB); the extracted text confirms `v3.56.0` and `228 / 230` in the report, the deck and the speech script.
- [x] Full run `228 passed, 2 skipped`; ruff clean.

## Phase 361 — Documentation Catches Up With the Agent ✅
- [x] `README.md` gained a **v3.56.0 Highlights** block: intent scoring and session follow-ups, the confirmation gate, Apply/Dismiss with dismissal learning, the near-miss and rule-quality metrics with their alerts and Grafana panels, the guarded LLM narration and its live verification script, and the 24-hour simulation with the two defects it found.
- [x] `docs/FINAL_REPORT.md` gained contribution 8 with the same facts and an honest test line: **230 collected, 228 passed, 2 environment-gated** (it said 211 before).
- [x] Full run `228 passed, 2 skipped`; ruff clean.

## Phase 362 — Grafana Dashboard Opened for Real ✅
- [x] Started `grafana/grafana:11.3.0` in Docker with the repo's provisioning files and `infra/monitoring/grafana-dashboard.json`, then opened the dashboard in headless Chromium at 1920×1080.
- [x] All **14 panels** render in four rows; the two new ones are titled **AI Ops Agent Rule Quality** (bar gauge with the red `-0.25` region) and **AI Ops Agent Near Misses** (stat).
- [x] Every panel showed "No data" because the container had no Prometheus behind it — expected. Checked the queries instead: panel 13 reads `gridbalance_agent_rule_quality`, panel 14 reads `gridbalance_agent_near_misses`, and a live `format_prometheus_metrics()` run exports `gridbalance_agent_near_misses 2`, two `_near_miss_gap{rule,metric}` series and the aggregate series.
- [x] Panel 13 stays empty until an action has been recorded (there is no per-rule quality before the first outcome); the alert `GridBalanceAgentRuleDegraded` guards this with `_rule_quality_min < -0.25 and _rule_samples_max >= 3`.
- [x] Container removed afterwards; no runtime artefact was committed.

## Phase 363 — Auto Mode Stops Repeating the Same Action ✅
- [x] Browser E2E passed after the frontend edits: `GRIDBALANCE_BROWSER_E2E=1 uv run pytest -q tests/test_browser_e2e.py` → **1 passed** (desktop and mobile views in headless Chromium).
- [x] Found defect 3 in live auto mode: `tick()` runs every 5 cycles (10 s) and `_auto_execute()` had no memory, so the same `set_fleet_cap` was re-applied on every pass. A 30-cycle run wrote **12 identical outcomes** and kept R4 at the top of the loop, so the BESS and plan rules never got their turn.
- [x] `AIOpsAgent._auto_execute()` now fingerprints the action (`json.dumps(action, sort_keys=True)`) and skips it for `AUTO_REPEAT_COOLDOWN_S = 300` s. The same run now records **one outcome per rule** (R4, R6 and R11) instead of 12 duplicates, and each of them gets applied once.
- [x] `scripts/simulate_agent_day.py` now runs the day in `shadow` mode: it played the operator and pressed Apply itself, but `auto` mode made the core's own tick apply actions in parallel, so the two paths were competing. The day now reports 3 applied actions, `R4` n=2 with 50% success (confidence **-0.160**) and `R6` **+15.0 A**, still **0 violations** at a `99.0 A` peak.
- [x] New test asserts one outcome per action inside the cooldown. Full run `229 passed, 2 skipped`; ruff and mypy clean.

## Phase 364 — The Agent Panel Becomes a Chat ✅
- [x] `#ai-agent-card` opens as a conversation instead of a control board: one header line with the autonomy switch (**Off / Shadow / Autopilot**) and a status pill, a one-line hint that names the `6–32 A` and `≤ 99 A` limits, then the chat area.
- [x] Every recommendation is a chat bubble (`ul.agent-chat-stream > li.agent-insight`) with confidence, severity, evidence and its **Apply** / **Dismiss** buttons; the old duplicate summary line is now a screen-reader-only live region, so the same sentence is no longer printed twice.
- [x] Copilot answers arrive as chat turns: `renderCopilot()` appends a right-aligned question bubble and a left-aligned answer bubble to `#agent-copilot-answer`, keeps the last eight turns and scrolls the chat to the newest one.
- [x] The what-if sandbox, the fleet-cap/confidence badges, **Run analysis**, **Release fleet cap**, the outcome memory and the decision log all moved behind one collapsed drawer: **Advanced: what-if, memory & decision log**.
- [x] **Autopilot** replaces the ambiguous **Auto** label (EN) and **Otopilot** (TR); the hint explains that the agent then applies its own safe actions while the IEC limits still hold.
- [x] Verified in a real browser: 1440×1000 and 390×844, a question typed and answered, two bubbles rendered (1 question, 1 answer), no horizontal overflow, the Autopilot button visible at 68×21 px on mobile. Screenshots: `/tmp/agent2_desktop.png`, `/tmp/agent_mobile_head.png`.
- [x] The Playwright E2E now opens the Advanced drawer before touching the what-if controls and asserts the question bubble. Full run `229 passed, 2 skipped`; browser E2E `1 passed`; `index.html` stays at 499 lines.

## Phase 365 — Deck Screenshots Come From the App Itself ✅
- [x] New `scripts/capture_ui_evidence.py` starts the app on a free port, opens `/?demo=1` (the same browser-side simulator the public GitHub Pages demo runs, because this machine has no MQTT broker) and writes `deliverables/evidence/ui_overview.png`, `ui_chargers.png`, `ui_audit.png` and `ui_ai_planner.png` at 1600×1000.
- [x] `scripts/build_submission.py` no longer reads hand-taken screenshots from an absolute path under `~/.gemini/…`; `UI_SHOTS` now points at the four files in `deliverables/evidence/`, so the deck builds on any machine and always shows the current interface.
- [x] Fixed the deck's slide 11: the heading wrapped into the cards, so `_style_light_slide` now shrinks a title longer than 52 characters to 23 pt and the heading reads "4-View CPO Cockpit: Feeder, Chargers, Audit & AI Planner".
- [x] Fixed the screenshot boxes on the same slide: pictures are fitted by height (1.92 in) and centred, so a 16:10 capture no longer spills over the bullet list.
- [x] Checked the rendered slide as an image (`soffice` → PDF → PNG): title on one line, three cards clean, bullets below the images. Rebuilt the PDF (2731 KB), PPTX (2533 KB), ZIP (4962 KB) and `sunum.pdf`.
- [x] Full run `229 passed, 2 skipped`; ruff clean.

## Phase 366 — Release v3.57.0 and Documents That Match the Chat Panel ✅
- [x] `APP_VERSION` moved to `3.57.0`; the cache-busting `?v=` tags in `frontend/index.html`, the printable report header and the static demo's version string follow.
- [x] `README.md` gained a **v3.57.0 Highlights** block: the chat panel, the single **Advanced** drawer, Autopilot with its five-minute per-action cooldown, the fixed congestion rule and outcome score, and the generated deck screenshots.
- [x] `docs/SLIDES.md` slide 6b now describes the chat panel, Autopilot and the learning loop instead of the retired "Agent Lab" wording; `docs/ARCHITECTURE.md` documents the bubble markup, the eight-turn history and the autopilot cooldown inside the architecture; `docs/FINAL_REPORT.md` gained contribution 9.
- [x] Rebuilt the deliverables: report `230 / 232` at `v3.57.0`, deck, ZIP and `sunum.pdf`.
- [x] Full run `230 passed, 2 skipped`; ruff clean.

## Phase 367 — Autopilot Survives a Restart ✅
- [x] `AIOpsAgent.__init__` now reads `GRIDBALANCE_AGENT_MODE` (`off | shadow | auto`, default `shadow`, unknown values fall back to `shadow`), so a site that wants the agent to manage itself sets one variable and keeps it after every restart. Documented in `.env.example`.
- [x] New test pins the behaviour for `auto`, `SHADOW`, an invalid value and an unset variable.
- [x] The top-bar DER switch now reads **DER Autopilot** in English and **DER Otopilot** in Turkish, so it can no longer be confused with the agent's Autopilot mode.

## Phase 368 — Mobile Chat Covered and the Static Demo Checked ✅
- [x] `tests/test_browser_e2e.py` now asks a question on a 390×844 viewport, asserts the question bubble, at least one answer, no horizontal overflow, that the Autopilot switch is reachable, and that clicking Autopilot then Shadow repaints the pill after the next 2 s snapshot.
- [x] Ran the panel in the static demo (`?demo=1`, `window.IS_STATIC_PAGES === true`): "Cap the feeder at 70 A" returned `action · 94%` with the simulated cap verdict, so the GitHub Pages demo kept its copilot after the redesign. Screenshot: `/tmp/demo_chat.png`.
- [x] Full run `230 passed, 2 skipped`; browser E2E `1 passed` (`13.3 s`); ruff clean.

## Phase 369 — The Deck Finally Has an AI Ops Agent Slide ✅
- [x] New **slide 12 / 14 — "11 • AI OPS AGENT (v3.57.0) — Agent Chat: Explainable, Guardrailed Autopilot"**: three pillars on the left (12 ranked rules, one safe executor clamped to `6–32 A` / `99 A`, Autopilot with outcome-memory learning), the live chat panel on the right with a caption and three measured bullets (`0.0%` feeder violations over a simulated day, same rules in both modes, near-miss and rule-quality metrics on Grafana).
- [x] `scripts/capture_ui_evidence.py` now also captures `deliverables/evidence/ui_agent_chat.png`: it switches to the charger view, triggers the HVAC-surge scenario so an actionable insight exists, asks one question and screenshots the card.
- [x] Renumbered the deck: console slide stays `10`, the agent is `11`, the stress test `12` and the final results `13`; every footer moved from `X / 13` to `X / 14` and the reorder loop now moves six new slides.
- [x] `scripts/submission_sunum_pdf.py` gained the presenter card for the agent (40 s, three cues) and now derives the deck size (`{slides}`) and the test sentence (`{passed} of {total}`) from the live data instead of hard-coded numbers.
- [x] Rendered slides 12, 13 and 14 through `soffice` → PDF → PNG and fixed two layout problems on the way: card text overflowed its box, and the right column had no content under the caption.
- [x] Full run `230 passed, 2 skipped`; ruff clean; `sunum.pdf` reads "14-slide" with `SLIDE 12 / 14` for the agent.

## Phase 370 — The Mode You Pick in the UI Survives a Restart ✅
- [x] New `backend/agent_settings_db.py` (`AgentSettingsStore`) adds a tiny `agent_settings` key/value table to `TelemetryDatabase`; kept in its own mixin so `database.py` stays at 481 lines.
- [x] `POST /api/agent/autonomy` now stores the mode, and `ControlCoreState.__init__` restores it before the first control cycle, so pressing **Autopilot** outlasts a restart. `GRIDBALANCE_AGENT_MODE` only sets the default for a fresh database.
- [x] New test posts `auto` through the REST API, closes the database, opens a second core on the same file and asserts the mode came back as `auto`.
- [x] README and `docs/ARCHITECTURE.md` describe the new table and the precedence order.
- [x] Full run `231 passed, 2 skipped`; ruff and mypy clean.

## Phase 371 — The Chat Survives a Page Reload ✅
- [x] `frontend/agent-lab.js` stores the last eight question/answer turns in `localStorage` (`gridbalance-agent-chat`), restores them as plain bubbles on load, and adds **Clear chat** to the Advanced drawer, which wipes both the transcript and the stored copy. Storage failures (private mode, full quota) are ignored, so the chat keeps working for the current view.
- [x] New i18n strings `agent_chat_clear` / `agent_chat_cleared` (EN + TR); `index.html` stays at 499 lines.
- [x] Verified in headless Chromium: one turn produced, page reloaded, the turn came back with the same answer text, and **Clear chat** left zero turns and a null localStorage key.
- [x] Full run `231 passed, 2 skipped`; browser E2E `1 passed`; ruff clean.

## Phase 372 — Keyboard and Screen-Reader Pass on the Chat ✅
- [x] Measured the panel in headless Chromium with `?demo=1`: the composer and the Autopilot button are both reachable with **Tab**, pressing **Enter** in the composer sends the question, the input carries `aria-label="Ask the agent"`, and the card exposes four live regions.
- [x] Contrast ratios on the light theme: hint `7.58:1`, answer text `4.76:1`, metadata badge `15.42:1` — all pass WCAG AA for body text, so no colour change was needed.
- [x] The conversation container is now focusable and named (`tabindex="0" role="region" aria-label="Agent conversation"`) so a keyboard user can scroll old turns, and the transcript is a `role="log"`.
- [x] The browser E2E sends its mobile question with **Enter** instead of a mouse click and asserts the focusable container, so the keyboard path cannot regress silently.
- [x] Full run `231 passed, 2 skipped`; browser E2E `1 passed`; `index.html` stays at 499 lines.

## Phase 373 — The Deck Outline Caught Up With the Deck ✅
- [x] `docs/SLIDES.md` still described an 11-slide deck with `6b` / `6c` substeps and a v3.46.0 header. Rewritten to the real 14 slides, in the built order, with the current numbers (`231 / 233` at the time, now `234 / 236`), and the release-note dump that lived inside it removed — that history belongs in `README.md` and `PLAN.md`.
- [x] Fact-checked every number I put in that outline: `scripts/simulate_agent_day.py` reports 12 of 12 vehicles served, peak `99.0 A`, **0 violations**; the Grafana dashboard has exactly 14 panels and 13–14 are the agent panels; `agent_rules.py` defines `R1`–`R12`; `agent_memory.py` moves confidence by at most 5 points. An invented "Kunbus RevPi" line was replaced with the real `edge_hw/` target.
- [x] New `tests/test_deck_doc_sync.py` (3 tests) ties the outline to `SLIDE_SCRIPTS`: heading numbers must run 1..N, the header must state the real count, and the presenter cards must be numbered in order. Four older docs tests asserted the deleted `130+` / `135+` milestone strings; they now check the version and the results slide instead.
- [x] Also fixed two `int(object)` type errors (`submission_sunum_pdf.py`, new test) — `mypy backend tests` is down from 8 to 6 errors, all remaining ones pre-existing elsewhere.
- [x] Full run `234 passed, 2 skipped`; ruff clean; deliverables rebuilt (`234 / 236` in the PDF, 14-slide PPTX).

## Phase 374 — The Final Report Now Explains the Agent ✅
- [x] `GridBalance-IoT_Final_Report.pdf` had eight sections and **no AI Ops Agent section at all**, although the deck has a slide and the README has a chapter. `scripts/submission_report_html.py` now renders **section 08 — "AI Ops Agent: Chat, Guardrails & Autopilot"** on its own page: three pillar cards (12 + fallback rules, one executor at `6–32 A` / `≤ 99 A`, Autopilot with the `300 s` cooldown), six bullets (chat panel, stored mode, guardrails, measured learning with the `/metrics` names, number-checked narration, the 24 h evidence run) and Figure 7 with the agent chat screenshot.
- [x] The screenshot is wired through `UI_SHOTS["agent_chat"]` with a fallback to the audit shot, so a missing capture cannot break the build.
- [x] Rendered page 9 and read it: heading, cards, bullets and figure all fit inside the A4 page, footer reads "Page 9 of 9".
- [x] `docs/FINAL_REPORT.md` refreshed too: the chat section now names `localStorage`, **Clear chat** and the `agent_settings` table, and the suite line reports the real `234 / 236`.
- [x] Full run `234 passed, 2 skipped`; ruff clean; PDF 2834 KB, ZIP 5147 KB.

## Phase 375 — Deliverable Build Works From a Clean Clone ✅
- [x] The deck builder depended on a Pre-Presentation template stored outside the repo (an absolute path under a personal `.gemini` folder). Copied the template into `deliverables/pre_presentation_template.pptx` and removed the hard-coded fallback from `scripts/build_submission.py`, so `GRIDBALANCE_PRE_PPTX` is now only an optional override.
- [x] New test in `tests/test_submission_deliverables.py` asserts the bundled template exists.
- [x] Rebuilt report, deck, ZIP and `sunum.pdf` with `GRIDBALANCE_PRE_PPTX` unset; full run `288 passed, 2 skipped`; ruff and mypy clean.

## Phase 376 — Test Counts in Docs Match the Suite ✅
- [x] After the bundled-template test was added, README, `docs/FINAL_REPORT.md`, `docs/SLIDES.md` and the pending deliverable statistics still cited 289 tests (287 local). Updated them to 290 collected (`288 passed` locally, 2 env-gated; `290/290` with browser + Docker E2E flags) and rebuilt report, deck, ZIP and `sunum.pdf` from the live counts.

## Phase 377 — Repo-Wide Lint & Type Checks Are Clean ✅
- [x] `ruff check .` now ignores the third-party `.agents` skill scripts via `extend-exclude` and passes; `mypy` now covers `tests/` and `scripts/` (`explicit_package_bases`), fixing 10 type errors (function-as-type `Presentation`, `Image.LANCZOS`, Playwright viewport dict, untyped `evse`, unused ignores, lambda signature mismatch, dict inference in an agent test, `re.search` union access in `submission_stats`, and `__exit__` return type).
- [x] CI now runs `ruff check .` and `mypy backend/ shared/ simulators/ edge_hw/ tests/ scripts/`; README commands match. Full run `288 passed, 2 skipped`.

## Phase 378 — Console XSS Hardening ✅
- [x] Session rows, billing pills and OCPP call frames were built with raw `innerHTML` interpolation, so a crafted `session_id`, `evse_id`, status, OCPP action or payload could inject markup into the operator console. `frontend/audit.js` now escapes every dynamic field with `auditEsc` and escapes handler arguments with `auditArg`; `frontend/evse-cards.js` does the same for EVSE ids, statuses, phases and model names, and patches cards by `dataset.evse` instead of a CSS selector built from the id.
- [x] New Playwright check in `tests/test_browser_e2e.py` serves malicious `<img onerror=…>` strings from `/api/sessions` and `/api/ocpp/logs` on a non-demo page, then asserts the text is shown literally, no `<img>` element exists in either list, and the onerror flag is never set.
- [x] `node --check` on all frontend scripts, browser E2E, full suite, ruff and mypy clean. GitHub Pages serves the same `frontend/` files after push.

## Phase 379 — Unknown EVSE Commands Return 404 ✅
- [x] EVSE-scoped POST endpoints (`remote-start`, `remote-stop`, `reset`, `fault`, `trigger-meter`, `get-config`, `availability`, `unlock`, `clear-cache`, all OCPP 2.0.1 event endpoints) previously accepted any id and wrote commands, alerts and OCPP logs under it. They now share `_require_evse`, return `404 Unknown EVSE …` for ids outside the fleet, and the existing OCPP device-model test covers every suffix.
- [x] Removed the now-redundant second lookup in `GET /api/evse/{evse_id}/ocpp201`. Full suite `288 passed, 2 skipped`; ruff and mypy clean.

## Phase 380 — Login Attempts Are Rate Limited ✅
- [x] `POST /api/auth/login` was public and outside `require_api_key`, so API keys could be guessed without any cap. The handler now calls `enforce_rate_limit(request)` before `resolve_role_for_key`, sharing the same per-client and database window as write endpoints.
- [x] `test_rbac_bearer_login_and_site_activation` now drives two wrong keys to 401 and a third attempt to 429. Targeted tests 26 passed; ruff and mypy clean.

## Phase 381 — Non-Finite Inputs and Dataset Ranges Are Safe ✅
- [x] Pydantic request models for control, EVSE, and agent endpoints reject `NaN`/`Infinity` (`allow_inf_nan=False`), `POST /api/evse/{id}/cap?cap_a=nan` returns `400`, and uploaded CSV replay rows are clamped to `0–90 A` base load, `0–40 A` solar and `0–4` connected EVs (also re-clamped in the scenario orchestrator).
- [x] Rejecting a non-finite float exposed a real 500: FastAPI's default validation handler echoed the NaN input and `json.dumps` refused it. A custom `RequestValidationError` handler now maps non-finite floats to labelled strings and returns a clean 422.
- [x] Existing API and CSV replay tests cover 422/400 and clamp checks. Full suite, ruff and mypy clean.

## Phase 382 — Config Guards and Restore Temp Cleanup ✅
- [x] `PUT/POST /api/config` now rejects `NaN`/`Infinity` like the other numeric models (`ConfigUpdateRequest.allow_inf_nan=False`).
- [x] `restore_sqlite_backup` and `restore_postgres_backup` now remove the temporary decompression directory after a `.gz` restore, so repeated restores do not leak `/tmp` folders.
- [x] API and backup test groups pass (14 targeted); ruff and mypy clean.

## Phase 383 — Malformed Meter/Simulator Frames Cannot Poison State ✅
- [x] `on_meter_telemetry` accepted `NaN`/`Infinity`, negative and arbitrarily huge `base_load_a` values, which propagated into `managed_total_a` (a `1e9 A` reading produced a `1e9 A` snapshot). Non-finite readings are now ignored with a warning, and valid readings are clamped to `0–200 A`, matching simulator bounds.
- [x] `sim_actions._clamp` rejects non-finite values instead of silently mapping `NaN` to the upper bound, and `EVSETelemetry` sets `allow_inf_nan=False`.
- [x] The malformed-payload test now covers NaN actions, non-finite/negative/extreme meter frames. 30 targeted tests passed; ruff and mypy clean.

## Phase 384 — Malformed Alert Frames Cannot Crash the Event Loop ✅
- [x] `on_alert` with non-string `source` or `message` (for example a list or object from an MQTT alert frame) raised a Pydantic `ValidationError` inside the event-loop callback. Non-dict payloads now fall back to `{}`, severity is normalised to the three allowed literals, and source/message are coerced to bounded strings (`64`/`500` chars).
- [x] The malformed-payload test covers list/object alert fields and a non-dict payload. Full suite `288 passed, 2 skipped`; ruff and mypy clean; `control_core.py` stays at 498 lines.

## Phase 385 — Final Escape Gaps, URL Encoding & Doc Version Sync ✅
- [x] `frontend/pwm-scope.js` now escapes EVSE ids before inserting them into the `#pwm-scope-meta` row and the twin live overlay (`esc` helper), closing the last unescaped `innerHTML` EVSE-id interpolation left after the Phase 378 hardening pass.
- [x] `frontend/fleet-compare.js` and `frontend/digital-twin.js` encode EVSE ids in `fetch` URLs with `encodeURIComponent`.
- [x] The browser E2E XSS guard now calls `window.renderPwmScope()` with a malicious EVSE id and asserts the PWM meta shows it as literal text with no `<img>` element.
- [x] The README deliverables bullet and the `docs/FINAL_REPORT.md` range arrow now cite `v3.90.14`; deliverables were rebuilt after the change. Full `GRIDBALANCE_BROWSER_E2E=1 GRIDBALANCE_DOCKER_E2E=1 uv run pytest -q` → `290 passed`; `ruff check .`, `mypy .` and `node --check` are clean.

## Phase 386 — Remaining EVSE URLs Encoded & Demo Decoding Parity ✅
- [x] Every remaining `fetch` URL in `frontend/audit.js`, `frontend/controls.js`, `frontend/app.js` and `frontend/ai-view.js` now passes the EVSE id (and bulk action) through `encodeURIComponent`, so no raw id text reaches a request path.
- [x] The demo fetch handlers (`frontend/demo-sim.js`, `frontend/demo-state.js`) decode the EVSE/site/dataset path segment with `decodeURIComponent`, keeping demo mode aligned with the encoded requests.
- [x] `node --check` on every `frontend/*.js` file is clean; full `GRIDBALANCE_BROWSER_E2E=1 GRIDBALANCE_DOCKER_E2E=1 uv run pytest -q` → `290 passed`; ruff and mypy clean.

## Phase 387 — Stale Version & Test-Count Citations in Defense Docs ✅
- [x] `docs/DEMO_SCRIPT.md` header now reads `v3.16.0 → v3.44.0 → v3.76.0 → v3.90.14` (keeping the v3.16.0/v3.44.0 milestones the phase tests assert).
- [x] `docs/JURY_QA.md` header cites the current `v3.90.14` instead of `v3.85.0`.
- [x] `docs/SPEAKER_SCRIPT.md` Slide 9 now says **290** tests instead of the old **244**.
- [x] Doc tests and the full suite stay green; ruff and mypy clean.

## Phase 388 — Presenter Script Aligned With the 14-Slide Deck ✅
- [x] `docs/SPEAKER_SCRIPT.md` described an old 10-slide flow (with a garbled "Slide 10–12" block before "Slide 10 — Conclusion"). Rewritten so slides 1–14 match `docs/SLIDES.md` and `scripts/submission_sunum_pdf.py`: title/team, problem, adaptive allocation, production scope, architecture, security & fail-safe, application security, Autopilot/DER/EPDK, field edge & protocols, real data replay, web console, AI Ops Agent, scale proof, final results.
- [x] Speaker split table updated to the real deck (Berat: 1–3, 7, 12–14; Umut: 4–6, 8–9; Elif Yaren: 10–11 + live demo).
- [x] Same **290** tests, **0.015 ms** latency, **< 0.5 s** LWT and **6–32 A / <= 99 A** bounds as the deck; the verbatim English script still points to `deliverables/sunum.pdf`. Docs tests and the full suite stay green.

## Phase 389 — Demo Script Covers the 4th View & Q&A Savings Metric Fixed ✅
- [x] `docs/JURY_QA.md` Q9 claimed the AI Planner saves `~42%`; the measured figure everywhere else is `66.6 TL` vs `176.4 TL` = `62.2%`, so the question now says `~62%`.
- [x] `docs/DEMO_SCRIPT.md` skipped the AI Planner tab and never mentioned the PWM oscilloscope or the 3D Substation Digital Twin. Added a dedicated **AI Planner** step (`Apply Plan`, model card) and a twin/PWM line in the Chargers & Control step; the walkthrough renumbered to six steps ending with Production Readiness, and the stale "Auto" label for the agent's Autopilot mode is corrected.
- [x] Header keeps the `v3.16.0` / `v3.44.0` milestones asserted by `tests/test_phases_241_244.py`. Docs tests and the full suite stay green.

## Phase 390 — Architecture Docs Match the Real Module Layout ✅
- [x] README and `docs/ARCHITECTURE.md` claimed a `<= 485` line modularity limit, but `tests/test_phases_89_96.py` enforces `<= 500`; both now say `<= 500`.
- [x] `docs/ARCHITECTURE.md` section 6 now lists the newer modules it skipped: `db_lock.py`, `sim_actions.py`, `audit_store.py`, `settings.py`, `backup.py`, `logging_config.py`, the agent helpers (`agent_rule_utils.py`, `agent_settings_db.py`, `agent_copilot_tr.py`, `agent_intent.py`, `agent_narration.py`, `agent_v2g.py`), router `sites_auth.py`, and frontend files (`evse-cards.js`, `agent-fab.js`, `alert-tr.js`, `agent-tr.js`, `i18n-extra.js`, `digital-twin.js`, `fleet-compare.js`, `pwm-scope.js`, `jury-tour.js`, `tutorial.js`).
- [x] Docs tests and the full suite stay green; ruff clean.

## Phase 391 — Broken File References and Stale Slide Comments Fixed ✅
- [x] `docs/JURY_QA.md` cited a non-existent `edge_hw/esp32_evse/` folder for the 6 s watchdog. It now points to the real `simulators/evse_agent.py` and `edge_hw/esp32_cp_pwm.ino`.
- [x] `docs/SPEAKER_SCRIPT.md` Q&A named `evse_agent.py` without its folder; now `simulators/evse_agent.py`.
- [x] `scripts/generate_report.py` said its 60 s trace matched "Slide 7"; the stress proof is Slide 13.
- [x] `scripts/build_submission.py` comments called the stress and results slides 12/13 before the reorder; updated to their final Slide 13 / 14 labels.
- [x] Docs tests, full suite and ruff stay green.

## Phase 392 — Slide Outline Versions Match the Built Deck ✅
- [x] `docs/SLIDES.md` labelled Slide 11 as `v3.85.0` and Slide 12 as `v3.81.0`, but `scripts/build_submission.py` stamps both slides with the live `APP_VERSION` (`v3.90.14`) and the built PPTX shows it. The outline now cites `v3.90.14` for both.
- [x] Checked every other slide heading against the built deck order (1–14) and title text; no other mismatches remain. Docs tests and the full suite stay green.

## Phase 393 — Reset Demo Clears the Real Agent Chat ✅
- [x] `resetDemo()` in `frontend/controls.js` removed the wrong storage key (`gridbalance_agent_chat`) and cleared non-existent containers (`#agent-chat-history`), so the persisted conversation (`gridbalance-agent-chat`) and the visible chat turns survived a demo reset.
- [x] It now removes `gridbalance-agent-chat`, clears `#agent-copilot-answer` (and its `data-turns` flag), clears `#ai-fab-messages` and calls `_syncFabChat()` so the copilot drawer returns to its empty hint.
- [x] The browser E2E now clicks `resetDemo()` and asserts the storage key is gone and no user bubbles remain. `GRIDBALANCE_BROWSER_E2E=1` browser test passed; full `GRIDBALANCE_BROWSER_E2E=1 GRIDBALANCE_DOCKER_E2E=1 uv run pytest -q` → `290 passed`; ruff and mypy clean.

## Phase 394 — SQLite Path Setting Documented ✅
- [x] `GRIDBALANCE_DB_PATH` is read by `control_core.py`, `backup.py`, `backup_db.py` and `restore_db.py`, but it was missing from `.env.example`. Added it under the broker/database block with its default (`gridbalance.db`).
- [x] README now states that when `DATABASE_URL` is empty the core uses SQLite at `GRIDBALANCE_DB_PATH` and backups/restores resolve the same path.
- [x] `.env.example` keys now cover every runtime `GRIDBALANCE_*` variable except intentional backup S3 aliases and Alertmanager-only Slack vars. Full suite and ruff stay green.

## Phase 395 — Presenter Script and Demo Guide Match the 14-Slide Deck ✅
- [x] `scripts/submission_sunum_pdf.py`: speaker split now reads `Slides 1–3, 7, 12–14` for Berat, matching `docs/SPEAKER_SCRIPT.md` and the 14-slide deck.
- [x] Slide 11 speech now names the fourth view (AI Planner: forecast, 48-slot tariff schedule, Apply Plan); cue notes the slide shows 3 cards and AI Planner opens live; pointer action names the 3 cards.
- [x] Live Demo Quick Runbook adds an AI Planner step with Apply Plan.
- [x] `docs/DEMO_GUIDE.md` adds the AI Planner step before the 60s stress test; validation table and Pure Light Theme text stay.
- [x] Rebuilt `deliverables/sunum.pdf` only; report/PPTX content was identical so timestamp-only binaries were restored. Deck sync tests and ruff/mypy pass.

## Phase 396 — Architecture Module List and Report Doc Links Complete ✅
- [x] `docs/ARCHITECTURE.md` section 6 now lists `leader_election.py` and `leader_store.py`, plus the four one-line re-export shims (`leader.py`, `leader_lock.py`, `leadership.py`, `election.py`).
- [x] `docs/FINAL_REPORT.md` reference docs line now links `DEMO_SCRIPT.md`, `SPEAKER_SCRIPT.md` and `JURY_QA.md` beside the existing docs.
- [x] Scans confirm every backticked file path in README/docs resolves, all 27 static asset URLs exist, all inline HTML/JS click handlers are defined, and frontend/backend module lists match the files.

## Phase 397 — Translation Coverage Counts Corrected in Docs ✅
- [x] Verified the real numbers: `frontend/alert-tr.js` has 85 Turkish rules; the coverage test extracts 78 unique backend/demo alert templates; `tests/test_tr_translation_coverage.py` has 5 tests and `tests/test_submission_deliverables.py` has 5 tests.
- [x] README now says "85 Turkish alert rules render all 78 extracted backend/demo alert templates" and "5 regression tests" (was 87 templates / 4 tests).
- [x] `docs/FINAL_REPORT.md` now cites "five translation-coverage regression tests", "78 extracted alert templates against 85 Turkish alert rules", and "five deliverable-structure tests".
- [x] Coverage, deliverables and full standard suites pass; ruff clean.

## Phase 398 — MQTT Client Security Variables Documented ✅
- [x] `.env.example` now lists `MQTT_USERNAME`, `MQTT_PASSWORD` and `MQTT_TLS_CA` under the broker block with a note that `shared/mqtt_config.py` reads them.
- [x] README production section now states where MQTT v5 credentials and TLS 1.3 CA come from and that `MQTT_HOST` / `MQTT_PORT` select the broker.
- [x] Runtime env scan now shows only build/test-only script variables and intentional S3/offsite aliases outside `.env.example`; full standard suite and ruff pass.

## Phase 399 — Report Text Describes CI Test Flags Correctly ✅
- [x] `scripts/submission_report_html.py` no longer says CI sets both E2E flags. It now states that the MQTT stress test uses a local Mosquitto binary or `GRIDBALANCE_DOCKER_E2E=1` for Docker, the browser E2E test sets `GRIDBALANCE_BROWSER_E2E=1`, and CI installs Mosquitto and sets the browser flag.
- [x] `README.md` test section notes the Mosquitto binary / `GRIDBALANCE_DOCKER_E2E=1` and `GRIDBALANCE_BROWSER_E2E=1` behavior; `docs/FINAL_REPORT.md` explains the CI path accurately.
- [x] Rebuilt `deliverables/GridBalance-IoT_Final_Report.pdf`, its bundle copy and the submission ZIP; PPTX and `sunum.pdf` were content-identical, so their previous bytes were kept. Full standard suite passes.

## Phase 400 — Benchmark Script Docstring and Endpoint Audit ✅
- [x] `scripts/generate_report.py` docstring no longer calls the benchmark "deterministic": the CSV rows are reproducible, but `compute_latency_ms` is measured at run time.
- [x] Audited every `/api/...` path mentioned in README and `docs/*.md` (37 paths) against FastAPI's OpenAPI paths (106 API paths); all documented endpoints exist.
- [x] Full standard suite and ruff pass; no runtime behavior changed.

## Phase 401 — Shared and Simulator Modules Listed in Architecture ✅
- [x] `docs/ARCHITECTURE.md` now documents `shared/` (`config.py`, `models.py`, `mqtt_config.py`) and `simulators/` (`evse_agent.py`, `meter_agent.py`, `runner.py`) alongside the existing backend, frontend and edge sections.
- [x] Full standard suite and ruff pass; no runtime behavior changed.

## Phase 403 — Architecture Shorthand Path Qualified ✅
- [x] `docs/ARCHITECTURE.md` cited `` `routers/ai.py` `` in the AI Planner section without the `backend/` prefix, so the backticked path did not resolve from the repo root. Expanded to `` `backend/routers/ai.py` ``; the file exists at that path.
- [x] Re-ran the backticked-file-path scan over README and `docs/*.md`: the only remaining non-resolving token is the `/openapi.json` URL endpoint, which is intentional. ruff, mypy, `node --check` on every `frontend/*.js`, and the standard suite (`288 passed, 2 skipped`) stay green; working tree clean.

## Phase 402 — Report Agent Rule Count Corrected ✅
- [x] `scripts/submission_report_html.py` pillar card now reads "13 ranked" instead of "12 + fallback", matching the 13 AI Ops Agent rules (R0–R12) cited in README, ARCHITECTURE, FINAL_REPORT, SLIDES and the deck.
- [x] Rebuilt `deliverables/GridBalance-IoT_Final_Report.pdf` and the submission ZIP; PPTX and `sunum.pdf` content unchanged, so their previous bytes were kept.
- [x] Full standard suite (288 passed, 2 skipped), ruff and mypy clean.

## Phase 404 — OCPP 2.0.1 Security Profile 2 & Hardware-Free Scale Proof (`v3.91.0`) ✅
- [x] Added `backend/ocpp_security.py`: CSR validation, HMAC-SHA256 signed station/contract certificate issuance and verification (`issue_certificate` / `verify_certificate`, expiry + tamper detection), OCPP CALL-frame signatures with timestamp-skew checks (`sign_frame` / `verify_frame_signature`), and a bounded TTL `ReplayGuard`.
- [x] Wired `backend/ocpp_ws.py` to the security module: every CALL frame is checked against duplicate `uniqueId` replay, optional signed frames (`[2, id, action, payload, {alg,timestamp,nonce,signature}]`) are verified before processing, replayed nonces are rejected, and `GRIDBALANCE_OCPP_REQUIRE_SIGNED=1` refuses unsigned frames with a `SecurityError` CALLERROR. `SignCertificate` now validates CSRs (`Rejected` on invalid input) and returns a real signed certificate; `Get15118EVCertificate` returns a base64 signed contract-certificate bundle; new `GetCertificateStatus` verifies a certificate and returns an OCSP-like result. Five new alert templates have Turkish rules in `frontend/alert-tr.js`.
- [x] Added `backend/scale_harness.py` + `scripts/scale_benchmark.py` + generated `docs/SCALE_REPORT.md` and `data/scale_benchmark.json`: deterministic 100/500/1000-EVSE mixed-phase fleets with load waves, 5% dropouts, 94 A surges and thermal/voltage derating every 13th cycle; **0 over-limit phase violations, 0 bounds violations**; p95 cycle latency ~2 ms / ~47 ms / ~180 ms, well below the 2,000 ms loop budget.
- [x] Added `tests/test_scale_and_ocpp_security.py` (6 tests) covering CSR/certificate round-trips, tamper/expiry, frame signatures, replay guard, signed-only mode, OCPP certificate actions and the 500-EVSE safety envelope. Documented `GRIDBALANCE_OCPP_SECRET` and `GRIDBALANCE_OCPP_REQUIRE_SIGNED` in `.env.example`, updated README v3.91.0 highlights, `docs/ARCHITECTURE.md` module lists and `docs/JURY_QA.md` Q6/Q10.
- [x] Bumped `APP_VERSION` to `3.91.0` (demo version, asset query strings, audit report fallback). Full standard suite, ruff, mypy and node syntax checks stay green.

## Phase 405 — Carbon-Aware Predictive Charging Objective (`v3.92.0`) ✅
- [x] Extended `backend/smart_planner.py` with `carbon_intensity_g(hour)` (deterministic hourly grid carbon-intensity anchors) and an `objective` parameter (`cost` default, `carbon`, `balanced` ranked by normalised price+carbon). Plans now include per-EVSE `planned_co2_g` / `asap_co2_g` / `co2_saved_g` and summary `planned_co2_kg` / `asap_co2_kg` / `co2_saved_kg` / `co2_saved_pct` / `carbon_intensity_g_per_kwh`; slots expose `carbon_g_per_kwh`. Safety and feasibility logic is unchanged across objectives.
- [x] Wired `GET /api/ai/plan`, `GET /api/ai/forecast` and `POST /api/ai/apply` (`backend/routers/ai.py`) to accept and validate `objective` (`cost|carbon|balanced`, 422 otherwise), with static-demo parity in `frontend/demo-sim.js` and the JS planner in `frontend/ai-planner.js`.
- [x] Updated the AI Planner view (`frontend/ai-view.js`) with an objective selector, CO₂ savings in the savings card and `carbon_g_kwh` in the CSV export.
- [x] Added `tests/test_carbon_planner.py` (6 tests) covering the intensity curve, safety bounds + cost/carbon dominance for all objectives, unknown-objective fallback, API validation, Python/JS parity and UI/demo wiring. Bumped `APP_VERSION` to `3.92.0` (demo version, asset query strings, audit report fallback, docs/JURY_QA.md).

## Phase 406 — OCPP 2.0.1 Smart Charging Profiles & Load-Balancer Enforcement (`v3.93.0`) ✅
- [x] Added `backend/ocpp_smart_charging.py`: `validate_charging_profile`, `ProfileStore` (bounded 64 profiles/EVSE, upsert by profile id or connector/stack/purpose), `limit_to_amps` (A or W, 3-phase/1-phase 400 V), `active()` stack precedence per purpose + minimum across purposes, `composite()` merged schedule over a horizon, `clear()` filters, and IEC 61851-1 validation (0 A pause, 6–32 A accepted, 1–5 A and >32 A rejected; period/expiry/kind/unit checks).
- [x] Wired `backend/ocpp_ws.py` actions `SetChargingProfile`, `ClearChargingProfile`, `GetChargingProfiles` and `GetCompositeSchedule` with per-core weakref profile stores, `log_ocpp` entries and a localized accepted-profile alert (`frontend/alert-tr.js`). Invalid payloads return `Rejected` without changing the active cap.
- [x] Added optional `profile_cap_a` to `EVSETelemetry` (`shared/models.py`), preserved it across telemetry updates in `backend/control_core.py`, and applied it in `backend/load_balancer.py` as `min(BMS taper, manual_cap_a, profile_cap_a)`; 0 A profiles pause the EVSE via `paused_ids` while feeder/phase safety stays enforced.
- [x] Added `tests/test_ocpp_smart_charging.py` (5 tests) covering validation/conversion, stack precedence/expiry, composite schedules/clear filters, WS actions + load-balancer cap + telemetry preservation, and 0 A pause under tight feeder. Bumped `APP_VERSION` to `3.93.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 407 — OCPP 2.0.1 Local Authorization List & Offline Token Enforcement (`v3.94.0`) ✅
- [x] Added `backend/ocpp_auth.py`: `LocalAuthStore` with monotonic `version`, Full/Differential `SendLocalList`, 2000-entry bound, OCPP 2.0.1 `idToken`/`idTokenInfo` and 1.6 `idTag`/`idTagInfo` normalisation, `Accepted`/`Blocked`/`Expired`/`Invalid`/`ConcurrentTx` status validation, ISO expiry checks, duplicate-token rejection and `summary()`.
- [x] Wired `backend/ocpp_ws.py`: `SendLocalList`, `GetLocalListVersion`, and enforcement in `Authorize` and `TransactionEvent(Started)` — blocked/expired/unknown tokens return `idTokenInfo.status`, cannot plug in an EV and raise the new localized alert. Empty list is backward compatible unless `GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH=1`.
- [x] Exposed `local_auth_list` summary in `GET /api/evse/{evse_id}/ocpp201` (existing endpoint, no new REST route), documented `GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH` in `.env.example`, added Turkish alert rule, README/ARCHITECTURE/JURY_QA updates.
- [x] Added `tests/test_ocpp_local_auth.py` (6 tests). Bumped `APP_VERSION` to `3.94.0` and regenerated the scale report.

## Phase 408 — OCPP 2.0.1 Connector Reservations & Token-Bound Session Enforcement (`v3.95.0`) ✅
- [x] Added `backend/ocpp_reservation.py`: `ReservationStore` with bounded 500 reservations, max 7-day horizon, `reserve()`/`cancel()`/`active()`/`match()`/`consume()`/`handle_status_update()`/`summary()`, OCPP 2.0.1 `idToken`/`expiryDateTime` and 1.6 `idTag`/`expiryDate` support, connector 0 wildcard, lazy expiry, and `Accepted`/`Occupied`/`Rejected` statuses.
- [x] Wired `backend/ocpp_ws.py`: `ReserveNow`, `CancelReservation`, `ReservationStatusUpdate`; `Authorize` and `TransactionEvent(Started)` enforce the hold (`NotAtThisTime` for other/missing tokens), matching sessions consume it. `ReserveNow` rejects tokens not `Accepted` by the local authorization list and connectors occupied by a vehicle. Added five localized alert rules in `frontend/alert-tr.js`.
- [x] Exposed `reservations` summary in existing `GET /api/evse/{evse_id}/ocpp201`; added `tests/test_ocpp_reservation.py` (6 tests). Bumped `APP_VERSION` to `3.95.0`, updated README/ARCHITECTURE/JURY_QA and regenerated the scale report.

## Phase 409 — OCPP 2.0.1 Signed Firmware Update Lifecycle (`v3.96.0`) ✅
- [x] Added `backend/ocpp_security.py` helpers `firmware_manifest_signature` / `verify_firmware_signature` (HMAC-SHA256 over `version|sha256|location`).
- [x] Added `backend/ocpp_firmware.py`: `parse_version`, `validate_update` (http(s) location, control-char/length guard, SHA-256 format, ISO schedule fields, signature verification, anti-rollback with explicit `allowDowngrade`), `FirmwareStore` (`schedule_update`, `apply_status`, `current_version`, `summary`), install-time signature re-verification, failure states clearing pending holds, bounded 20-entry history and per-core weakref registry.
- [x] Wired `backend/ocpp_ws.py` `UpdateFirmware` / `FirmwareStatusNotification` with `log_ocpp` and localized alerts (5 new Turkish rules in `frontend/alert-tr.js`); `/api/evse/{evse_id}/ocpp201` now reports live firmware version and `firmware` summary.
- [x] Added `tests/test_ocpp_firmware.py` (6 tests). Bumped `APP_VERSION` to `3.96.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 410 — OCPP 2.0.1 Certificate Lifecycle Management (`v3.97.0`) ✅
- [x] Added `backend/ocpp_certificates.py`: `CertificateStore` (`install`, `install_chain`, `delete`, `list_installed`, `summary`), `certificate_hash` / `canonical_certificate` / `parse_certificate` helpers, `handle_certificate_action` dispatcher and per-core weakref registry.
- [x] Validation: HMAC-SHA256 signature + validity window via `verify_certificate`, supported certificate-type whitelist, type-mismatch rejection, 8192-char payload bound, control-character guard, 3-certificate chain bound, 8-certificate per-EVSE capacity with atomic chain install, idempotent re-install by SHA-256 hash.
- [x] Wired `backend/ocpp_ws.py` for `InstallCertificate`, `DeleteCertificate`, `GetInstalledCertificateIds`, `CertificateSigned` with `log_ocpp` and 6 localized alerts in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes the `certificates` summary.
- [x] Added `tests/test_ocpp_certificates.py` (5 tests). Bumped `APP_VERSION` to `3.97.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 411 — OCPP 2.0.1 Variable Monitoring & Threshold Alerting (`v3.98.0`) ✅
- [x] Added `backend/ocpp_monitoring.py`: `MonitoringStore` (`set_monitoring`, `clear_monitoring`, `report`, `evaluate`, `summary`), validation/status helpers, `evaluate_monitors` and `handle_monitoring_action` dispatchers, per-core weakref registry.
- [x] Wired `backend/ocpp_ws.py`: `SetVariableMonitoring`, `ClearVariableMonitoring`, `GetMonitoringReport` actions plus monitor evaluation on `MeterValues` frames; 3 localized alert rules added in `frontend/alert-tr.js`.
- [x] Exposed `monitors` summary in existing `GET /api/evse/{evse_id}/ocpp201`; added `tests/test_ocpp_monitoring.py` (5 tests). Bumped `APP_VERSION` to `3.98.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 412 — OCPP 2.0.1 Remote Transaction Control (`v3.99.0`) ✅
- [x] Added `backend/ocpp_transactions.py`: `TransactionRegistry` (`start`, `stop`, `note_start`, `note_end`, `summary`), `note_transaction_start` / `note_transaction_end` station sync helpers, `handle_transaction_action` dispatcher and per-core weakref registry.
- [x] Guardrails: positive registry-unique `remoteStartId`, bounded/control-char-free idToken, local authorization list enforcement, reservation enforcement/consumption, occupied-connector rejection, monotonic per-EVSE transaction IDs, bounded 128-entry history with ending-record pruning.
- [x] Wired `backend/ocpp_ws.py`: `RequestStartTransaction` / `RequestStopTransaction` actions and `TransactionEvent(Started/Ended)` registry sync; 4 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes `transactions` summary.
- [x] Added `tests/test_ocpp_transactions.py` (5 tests). Bumped `APP_VERSION` to `3.99.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 413 — OCPP 2.0.1 Display Message Lifecycle (`v3.100.0`) ✅
- [x] Added `backend/ocpp_display.py`: `DisplayMessageStore` (`set_message`, `clear_message`, `list_messages`, `summary`), validation helpers, `handle_display_action` dispatcher and per-core weakref registry.
- [x] Validation and bounds: positive id, priority/state/format whitelists with granular statuses, safe language/content lengths, http(s) URI enforcement, ISO start/end windows, positive transaction ids, lazy expiry purge and 12-message per-EVSE capacity with in-place replacement.
- [x] Wired `backend/ocpp_ws.py`: `SetDisplayMessage`, `GetDisplayMessages`, `ClearDisplayMessage` actions; 5 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes a `display_messages` summary.
- [x] Added `tests/test_ocpp_display.py` (5 tests). Bumped `APP_VERSION` to `3.100.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 414 — OCPP 2.0.1 Log Collection Lifecycle (`v3.101.0`) ✅
- [x] Added `backend/ocpp_logs.py`: `LogStore` (`request_log`, `apply_status`, `summary`), URL/window/bounds validation helpers, `handle_log_action` dispatcher and per-core weakref registry.
- [x] Lifecycle: positive unique `requestId`, credential-free http(s) `remoteLocation` bound, retries/interval bounds, ISO non-future time windows, single active job cancellation (`AcceptedCanceled`), deterministic filenames, 20-job per-EVSE history pruning and strict `LogStatusNotification` transition validation.
- [x] Wired `backend/ocpp_ws.py`: `GetLog` and `LogStatusNotification` actions; 6 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes a `logs` summary.
- [x] Added `tests/test_ocpp_logs.py` (5 tests). Bumped `APP_VERSION` to `3.101.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 415 — OCPP 2.0.1 Security Event Lifecycle (`v3.102.0`) ✅
- [x] Added `backend/ocpp_security_events.py`: `SecurityEventStore` (`record`, `summary`), payload/timestamp/techInfo validation and critical/warning classification, `handle_security_event_action` dispatcher and per-core weakref registry.
- [x] Bounds & history: 1–64 character safe event types, ISO timestamps rejected when future or older than 30 days, control-free `techInfo` ≤512 chars, 50-event per-EVSE history pruning oldest entries first and monotonic per-EVSE sequences.
- [x] Wired `backend/ocpp_ws.py`: `SecurityEventNotification` now uses the module; 2 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes a `security_events` summary (`count`, `critical`, `last`, newest-first `events`).
- [x] Added `tests/test_ocpp_security_events.py` (5 tests). Bumped `APP_VERSION` to `3.102.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 416 — OCPP 2.0.1 Device-Model Variable Management (`v3.103.0`) ✅
- [x] Added `backend/ocpp_variables.py`: `VariableStore` (`get_variables`, `set_variables`, `record_report`, `summary`), typed `SmartChargingCtrlr`/`EVSE` registry, per-item status results, `handle_variable_action` dispatcher and per-core weakref registry.
- [x] Validation and safety: get batches 1–32 / set batches 1–16, safe component/variable names, IEC 6–32 A `MaxCurrentA`, allowed values for `Phases`/`AssignedPhase`/`V2GEnabled`/`TargetSoCPct`, read-only rejection, live EVSE state updates + bounded overrides, `NotifyReport` requestId/seqNo/reportData validation and 5-report history.
- [x] Wired `backend/ocpp_ws.py`: `GetVariables`, `SetVariables`, `NotifyReport` now dispatch to the module; 5 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes a `device_variables` summary.
- [x] Added `tests/test_ocpp_variables.py` (5 tests). Bumped `APP_VERSION` to `3.103.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 417 — OCPP 2.0.1 Device-Model Event Ingestion (`v3.104.0`) ✅
- [x] Added `backend/ocpp_events.py`: `EventStore` (`record`, `summary`), generatedAt/seqNo/tbc/eventData validation, component/variable/EVSE metadata parsing, `handle_event_action` dispatcher and per-core weakref registry.
- [x] Validation and bounds: 30-day non-future timestamp windows, entry timestamps constrained to `generatedAt`, 1–32 event entries with trigger and notification-type whitelists, bounded `actualValue`/`techCode`/`techInfo`, optional `cleared`/`transactionId`/`variableMonitoringId`, 100-event per-EVSE history with monotonic sequences.
- [x] Wired `backend/ocpp_ws.py`: `NotifyEvent` now dispatches to the module; 2 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes an `events` summary (`count`, `cleared`, `last`, newest-first `events`).
- [x] Added `tests/test_ocpp_events.py` (5 tests). Bumped `APP_VERSION` to `3.104.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 418 — OCPP 2.0.1 Connector Availability Lifecycle (`v3.105.0`) ✅
- [x] Added `backend/ocpp_availability.py`: `AvailabilityStore` (`apply`, `summary`), operationalStatus/evse/connectorId validation, live EVSE state enforcement, `handle_availability_action` dispatcher and per-core weakref registry.
- [x] Validation and bounds: 0–16 connector ids, case-insensitive `Operative`/`Inoperative` canonicalization, legacy `type`/`connectorId` compatibility, conflicting connector rejection, 50-entry per-EVSE history with monotonic sequences and sorted per-connector summary.
- [x] Wired `backend/ocpp_ws.py`: `ChangeAvailability` now dispatches to the module; 2 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes an `availability` summary (`count`, `inoperative`, `connectors`, `last`, newest-first `history`).
- [x] Added `tests/test_ocpp_availability.py` (5 tests). Bumped `APP_VERSION` to `3.105.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 419 — OCPP 2.0.1 Network Profile Management (`v3.106.0`) ✅
- [x] Added `backend/ocpp_network.py`: `NetworkProfileStore` (`set_profile`, `summary`), slot/connectionData/URL/auth/VPN validation, secret-redacted profile storage, `handle_network_action` dispatcher and per-core weakref registry.
- [x] Validation and bounds: `configurationSlot` 1–32, `ocppVersion`/`ocppInterface`/`ocppTransport` whitelists, credential-free `ws(s)` CSMS URL ≤512 chars, `messageTimeout` 1–300, `securityProfile` 0–3, optional identity/basicAuth/vpn validation, `FormationViolation` on malformed payloads, 16-profile per-EVSE cap with slot replacement, bounded 50-entry history with monotonic sequences.
- [x] Wired `backend/ocpp_ws.py`: `SetNetworkProfile` now dispatches to the module; 2 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes a `network_profiles` summary (`slotCount`, `activeSlot`, sorted `slots`, `count`, `last`, newest-first `history`).
- [x] Added `tests/test_ocpp_network.py` (5 tests). Bumped `APP_VERSION` to `3.106.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 420 — OCPP 2.0.1 Connector Unlock Lifecycle (`v3.107.0`) ✅
- [x] Added `backend/ocpp_unlock.py`: `UnlockStore` (`apply`, `summary`), connectorId/evseId validation, transaction-aware `OngoingAuthorizedTransaction` guard, `UnknownConnector` handling, `handle_unlock_action` dispatcher and per-core weakref registry.
- [x] Validation and bounds: required `connectorId` 0–16, optional non-negative `evseId`, malformed payloads return `FormationViolation`, connectors 0/1 inferred `Locked`/`Unlocked` from the connected-vehicle flag, 50-entry per-EVSE attempt history with monotonic sequences and sorted connector summary.
- [x] Wired `backend/ocpp_ws.py`: `UnlockConnector` now dispatches to the module; 4 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes an `unlocks` summary (`count`, `unlocks`, sorted `connectors`, `last`, newest-first `history`).
- [x] Added `tests/test_ocpp_unlock.py` (5 tests). Bumped `APP_VERSION` to `3.107.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.

## Phase 421 — OCPP 2.0.1 Vendor DataTransfer Dispatch (`v3.108.0`) ✅
- [x] Added `backend/ocpp_data_transfer.py`: `DataTransferStore` (`record`, `summary`), vendorId/messageId/data schema validation, GridBalance `Ping`/`GetStatus`/`V2GDispatch` handlers, UnknownVendorId/UnknownMessageId/Rejected outcomes, `handle_data_transfer_action` dispatcher and per-core weakref registry.
- [x] Safety and bounds: vendorId 1–255, messageId 1–50, data ≤512 control-free, V2GDispatch JSON enabled bool + amps 6.0–16.0 A applied to live V2G state and simulator sync, 50-transfer per-EVSE history with monotonic sequences.
- [x] Wired `backend/ocpp_ws.py`: `DataTransfer` now dispatches to the module; 4 localized alert rules in `frontend/alert-tr.js`; `GET /api/evse/{evse_id}/ocpp201` now exposes a `data_transfer` summary (`count`, `accepted`, `last`, newest-first `history`).
- [x] Added `tests/test_ocpp_data_transfer.py` (5 tests). Bumped `APP_VERSION` to `3.108.0`, updated README/ARCHITECTURE/JURY_QA and regenerated `docs/SCALE_REPORT.md`.
