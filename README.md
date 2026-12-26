# GridBalance-IoT

[![GridBalance-IoT CI](https://github.com/CODDIOM/GridBalance/actions/workflows/ci.yml/badge.svg)](https://github.com/CODDIOM/GridBalance/actions/workflows/ci.yml)
[![Live GitHub Pages Demo](https://img.shields.io/badge/GitHub%20Pages-Live%20Demo-14b8a6)](https://coddiom.github.io/GridBalance/)

**Smart EV Charging Load Balancing System** — COM473 (Internet of Things and Industry 4.0) Capstone Project, Istanbul Aydın University.

## Team & Responsibilities
| Member | GitHub | Role |
| :--- | :--- | :--- |
| **Berat Erol Çelik** | `@BerattCelikk` | Group Leader; System Architecture, Load-Balancing Engine, FastAPI Control Core |
| **Umut Odabaş** | `@Umutodabass` | Virtual EVSE & Feeder Meter Simulators, Mosquitto v5 Broker, OCPP 1.6 Mapping |
| **Elif Yaren Evin** | `@yarenn-code` | Web Operator Console, Live Telemetry Charts, Overload Alert Feed |

## Architecture (2-Second Closed Loop)
1. **Virtual & Physical Edge (`simulators/`, `edge_hw/`):** Python `asyncio` agents modeling **EVSE #1–#4** (IEC 61851-1 Mode 3, `6 A–32 A`, `1P/3P`, V2G discharge) and a **400 V 3-Phase Building Feeder Meter** (`100 A` main breaker), plus a Raspberry Pi / ESP32 HIL node (`edge_hw/esp32_mqtt_node.py`).
2. **MQTT v5 Broker (`infra/mosquitto/`):** Mosquitto v5 with per-device topic ACLs, TLS 1.3 (`mosquitto-tls.conf` + `gen_certs.sh`), QoS 1, and **Last Will and Testament (LWT)** + `6 s` heartbeat timeout fail-safe.
3. **Control Core (`backend/`):** FastAPI service running the 2 s phase-aware (`L1/L2/L3`) load-balancing engine (`Equal` & `SoC-Priority` with departure-time urgency), **Solar PV / BESS / V2G** DER offsets, **LoadForecaster** (`/api/forecast`), the **AI Planner** ML base-load forecast + 48-slot cost-aware schedule (`/api/ai/forecast|plan`), **OCPP 1.6J** (`SetChargingProfile`, `RemoteStart/Stop`, WS `/ocpp/{evse_id}`), SQLite/TimescaleDB audit logging, Prometheus `/metrics`, and CSV / Audit JSON exports.
4. **Web Operator Console (`frontend/`):** 4-view Navbar dashboard (`Overview`, `Chargers & Control`, `AI Planner`, `Audit & Sessions`) with live 100 A radial gauge, **GridBalance-IoT vs. Unmanaged** chart, projector-friendly light theme, and one-click **60-Second Stress Test**.

## Quick Start (Local Python + Mosquitto)

```bash
uv sync --extra dev
uv run python scripts/run_demo.py
```
Open **http://127.0.0.1:8000** in your browser.

## Quick Start (Docker Compose + TimescaleDB)

```bash
docker compose up --build
```

## Monitoring & Alerting

```bash
# Prometheus (:9090, rules from infra/monitoring/alerts.yml) + Alertmanager (:9093)
# + Grafana (:3000, provisioned dashboard)
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up --build
```

Grafana logs in with `admin` / `gridbalance_grafana`. In production `/metrics` requires an API key, so mount a key into Prometheus and enable the `authorization` block in `infra/monitoring/prometheus.yml`.

Prometheus forwards firing alerts to Alertmanager, which groups them by `alertname`/`component` and notifies Slack when a webhook is configured:

```bash
export GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL="https://hooks.slack.com/services/..."
export GRIDBALANCE_ALERT_SLACK_CHANNEL="#gridbalance-alerts"
```

Critical alerts (feeder `> 99 A`, stalled control loop, database/MQTT loss) repeat hourly while warnings stay grouped for four hours; a critical alert also inhibits warnings on the same component. Without a webhook URL, alerts still appear in the Alertmanager UI at `:9093` and require no notification credentials.

## v3.99.0 Highlights (`v3.98.0` → `v3.99.0`)
- **OCPP 2.0.1 remote transaction control (`backend/ocpp_transactions.py`, `backend/ocpp_ws.py`):** new WebSocket actions `RequestStartTransaction` and `RequestStopTransaction`. Starts require a positive registry-unique integer `remoteStartId` (duplicates rejected), a bounded idToken without control characters, `Accepted` status from the local authorization list (blocked/expired/unknown tokens rejected), a free connector (occupied connectors rejected) and respect active reservations (wrong token rejected, matching token consumes the hold). Accepted starts plug the EVSE, allocate monotonic per-EVSE `transactionId`s and record a 128-entry bounded history whose ended entries are pruned first. Stops only end a known active transaction and unplug the EVSE; malformed payloads and unknown/ended transactions return `Rejected`.
- **Station sync, alerts & device model:** station-originated `TransactionEvent(Started/Ended)` frames keep the same registry in sync (`note_transaction_start` deduplicates the same active token and closes previous active records; `note_transaction_end` closes active records), while blocked `Started` frames do not record a transaction. `GET /api/evse/{evse_id}/ocpp201` now includes a `transactions` summary (`active`, `transaction`, last 5 `history` entries). Four new alerts have Turkish rules in `frontend/alert-tr.js`.
- **Tests:** `tests/test_ocpp_transactions.py` adds 5 tests covering start validation/auth/reservations/stop transitions, WS start/stop actions + alerts/logs + device-model summary, blocked/malformed/unknown WS rejections, station `TransactionEvent` sync and reservation gating, and per-core isolation plus capacity pruning. Full standard suite: **339 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.98.0 Highlights (`v3.97.0` → `v3.98.0`)
- **OCPP 2.0.1 variable monitoring (`backend/ocpp_monitoring.py`, `backend/ocpp_ws.py`):** new WebSocket actions `SetVariableMonitoring`, `ClearVariableMonitoring` and `GetMonitoringReport`. Set requests are validated per spec: component and known variable required (`UnknownComponent` / `UnknownVariable`), supported monitor types only (`UpperThreshold`, `LowerThreshold`, `Delta`, `Periodic`, `OnChange` → `UnsupportedMonitorType`), severity 0–9, finite values (max 3, required for threshold/delta types, non-negative delta, positive periodic period), duplicate detection, id-based updates, ≤16 specs per batch and ≤32 monitors per EVSE. `ClearVariableMonitoring` returns `Accepted` / `NotFound` / `Rejected` per id; `GetMonitoringReport` filters by `monitoringCriteria` and `componentVariable`, returning `EmptyResultSet` when nothing matches and `FormationViolation` for malformed payloads.
- **Threshold evaluation & device model:** monitors are evaluated against live WS `MeterValues` readings (`CurrentA`, `SoCPct`, `MaxCurrentA`) with threshold/delta/change/periodic conditions, per-monitor 30 s alert cooldown, `triggered`/`triggers`/`lastValue`/`lastTriggeredAt` state and localized warning alerts. `GET /api/evse/{evse_id}/ocpp201` now includes a `monitors` summary (`count`, `triggered`, monitor list). Three new alerts have Turkish rules in `frontend/alert-tr.js`.
- **Tests:** `tests/test_ocpp_monitoring.py` adds 5 tests covering validation/statuses/capacity/updates, clearing/report filters/summary, threshold/delta/change/periodic evaluation with cooldown and invalid readings, WS actions + `MeterValues` evaluation + device-model summary, and mixed batches + per-core/EVSE isolation. Full standard suite: **334 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.97.0 Highlights (`v3.96.0` → `v3.97.0`)
- **OCPP 2.0.1 certificate lifecycle (`backend/ocpp_certificates.py`, `backend/ocpp_ws.py`):** the WebSocket adapter now supports `InstallCertificate`, `DeleteCertificate`, `GetInstalledCertificateIds` and `CertificateSigned`. Certificates are the HMAC-SHA256 signed JSON documents minted by `SignCertificate` / `Get15118EVCertificate`; every install (and every element of a 1–3 certificate chain) is verified for signature integrity and validity window, restricted to a whitelist of OCPP certificate types, bounded to 8192 chars per payload and 8 installed certificates per EVSE, and deduplicated by the SHA-256 `certificateHashData` hash over canonical JSON. Re-installing the same hash is idempotent; chains install atomically (capacity overflow rejects the whole chain).
- **Hash/type management & device model:** `GetInstalledCertificateIds` filters by certificate type (`Accepted` with hash list, `NotFound` when empty, `FormationViolation` for malformed filters); `DeleteCertificate` validates `SHA256` + 64-hex hashes and returns `Accepted` / `NotFound` / `Failed`; `CertificateSigned` accepts single certificates or chains. `GET /api/evse/{evse_id}/ocpp201` now includes a `certificates` summary (`installed`, per-cert hash, serial, subject, issuer, type, validity window, installedAt and `expired` flag). Six new alerts have Turkish rules in `frontend/alert-tr.js`.
- **Tests:** `tests/test_ocpp_certificates.py` adds 5 tests covering install validation (signature, expiry, type, size, control chars, capacity), chain validation + atomic capacity overflow, listing/type filters/deletion/summary expiry, WS lifecycle + device-model exposure + `GetCertificateStatus` integration, and per-core/per-EVSE store isolation. Full standard suite: **329 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.96.0 Highlights (`v3.95.0` → `v3.96.0`)
- **OCPP 2.0.1 signed firmware updates (`backend/ocpp_firmware.py`, `backend/ocpp_ws.py`, `backend/ocpp_security.py`):** the WebSocket adapter now implements `UpdateFirmware` and `FirmwareStatusNotification` over a per-EVSE firmware state machine. `firmware` payloads (OCPP 2.0.1 nested or flat) are validated: http(s) location with no control characters (≤512 chars), dotted numeric version (optional `v` prefix, equality/downgrade rejected unless `allowDowngrade=true`), 64-char SHA-256, ISO `retrieveDateTime`/`installDateTime`, and an HMAC-SHA256 manifest signature over `version|sha256|location` (`firmware_manifest_signature` / `verify_firmware_signature`). Invalid manifests return `Rejected` with a localized alert and never change the running version.
- **Install lifecycle & version visibility:** status notifications drive `Downloading → Downloaded → SignatureVerified → Installing → InstallRebooting → Installed`; failure states (`DownloadFailed`, `InstallationFailed`, `InstallVerificationFailed`, `InvalidSignature`) clear the pending hold while keeping the running firmware. `Installed` re-verifies the pending signature, advances `currentVersion` and appends to a bounded 20-entry history; invalid statuses or `Installed` without a pending update return a `FormationViolation` CALLERROR. `GET /api/evse/{evse_id}/ocpp201` now reports the live per-EVSE `chargingStation.firmwareVersion` plus a `firmware` summary (`currentVersion`, `status`, `pending`, `history`). Five new alerts have Turkish rules in `frontend/alert-tr.js`.
- **Tests:** `tests/test_ocpp_firmware.py` adds 6 tests covering version parsing and manifest/URL/SHA/signature/downgrade/ISO validation, lifecycle + 20-entry history bound, failure paths and install-time re-verification, WS lifecycle + device-model version update, downgrade/install-failure/FormationViolation paths, and per-core/per-EVSE store isolation. Full standard suite: **324 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.95.0 Highlights (`v3.94.0` → `v3.95.0`)
- **OCPP 2.0.1 connector reservations (`backend/ocpp_reservation.py`, `backend/ocpp_ws.py`):** the WebSocket adapter now implements `ReserveNow`, `CancelReservation` and `ReservationStatusUpdate` with OCPP 2.0.1 `idToken`/`expiryDateTime` and OCPP 1.6 `idTag`/`expiryDate` payloads. Validation enforces a positive `reservationId`, `connectorId` 0–32, safe token length/characters, an ISO expiry in the future and within 7 days, and a bounded 500-hold table; conflicts return `Occupied`, invalid payloads `Rejected`, and reserved tokens must be `Accepted` in the local authorization list. Holds are replaced by id, cover all connectors when `connectorId=0`, expire lazily, and `ReservationStatusUpdate` drops them on `Expired`/`Removed`.
- **Token-bound session enforcement:** while a connector is reserved, `Authorize` and `TransactionEvent(Started)` for a different (or missing) token return `NotAtThisTime` and cannot plug in an EV; the reserving token starts normally, consumes the hold and raises a localized alert. All reservation alerts are translated in `frontend/alert-tr.js`, and `GET /api/evse/{evse_id}/ocpp201` exposes a `reservations` summary (`active`, `reservation`) without any new REST route.
- **Tests:** `tests/test_ocpp_reservation.py` adds 6 tests covering validation/capacity, conflicts/connector scope/expiry/occupancy, cancel/status-update/consume summary, WS ReserveNow/CancelReservation/ReservationStatusUpdate + device model, Authorize/TransactionEvent enforcement + local-auth integration, and expired-hold release. Full standard suite: **318 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.94.0 Highlights (`v3.93.0` → `v3.94.0`)
- **OCPP 2.0.1 Local Authorization List (`backend/ocpp_auth.py`, `backend/ocpp_ws.py`):** access control is no longer a blind accept. `SendLocalList` accepts `Full` or `Differential` updates (OCPP 2.0.1 `idToken`/`idTokenInfo` and OCPP 1.6 `idTag`/`idTagInfo` shapes), requires a monotonically increasing version, validates status values (`Accepted`, `Blocked`, `Expired`, `Invalid`, `ConcurrentTx`), token length/control characters, ISO expiry timestamps, duplicate tokens and the 2000-entry bound; failures return `VersionMismatch`/`NotSupported`/`Failed` without mutating the store. `GetLocalListVersion` reports the current version.
- **Offline token enforcement:** `Authorize` and `TransactionEvent(Started)` resolve tokens against the local list — blocked/expired/unknown tokens return the OCPP status in `idTokenInfo`, raise a localized warning alert (`frontend/alert-tr.js`) and cannot plug in an EV. Entries expire by `cacheExpiryDateTime`/`expiryDate`. An empty list stays backward compatible (tokens accepted) unless `GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH=1` enforces an allow-list; `GET /api/evse/{evse_id}/ocpp201` now exposes a `local_auth_list` summary (`version`, `entries`, `blocked`, `last_authorization`). `GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH` is documented in `.env.example`.
- **Tests:** `tests/test_ocpp_local_auth.py` adds 6 tests covering payload/version validation, status/expiry resolution + strict mode, Differential/Full semantics, WS SendLocalList/Authorize/TransactionEvent enforcement, empty-list strict mode, and the device-model summary endpoint. Full standard suite: **312 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.93.0 Highlights (`v3.92.0` → `v3.93.0`)
- **OCPP 2.0.1 Smart Charging profiles (`backend/ocpp_smart_charging.py`, `backend/ocpp_ws.py`):** the WebSocket adapter now implements `SetChargingProfile`, `ClearChargingProfile`, `GetChargingProfiles` and `GetCompositeSchedule`. Profiles are validated and normalised (rate unit `A` or `W` converted to amperes, sorted periods, ISO `validFrom`/`validTo` expiry, `stackLevel` 0–9, 1–48 periods) and constrained to the IEC 61851-1 envelope: **0 A = pause**, **6–32 A** accepted, 1–5 A and >32 A rejected. Stack precedence is applied per purpose and the effective composite cap is the minimum across purposes; `GetCompositeSchedule` emits merged periods across the requested horizon.
- **Load-balancer enforcement (`shared/models.py`, `backend/load_balancer.py`):** a new optional `profile_cap_a` field is preserved across EVSE telemetry updates and applied as an extra per-EVSE cap on top of the BMS taper and operator `manual_cap_a`. A 0 A profile pauses the EVSE (listed in `paused_ids`); profiles can only lower a connector limit and can never relax the 100 A breaker / 99 A margin / phase headroom. The accepted-profile alert is localized in `frontend/alert-tr.js`.
- **Tests:** `tests/test_ocpp_smart_charging.py` adds 5 tests covering validation/rate conversion/IEC rejection, stack precedence and expiry, schedule periods + composite schedule + clear filters, WS set/composite/clear/load-balancer enforcement and 0 A pause safety. Full standard suite: **306 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.92.0 Highlights (`v3.91.0` → `v3.92.0`)
- **Carbon-aware predictive charging (`backend/smart_planner.py`, `frontend/ai-planner.js`):** the 48-slot / 24 h planner now takes an `objective` parameter — `cost` (default), `carbon` or `balanced` — and orders slots by a deterministic hourly Turkish grid carbon-intensity curve (fossil-heavy overnight/evening, lower midday solar share) instead of price alone. Every plan now reports per-EVSE `planned_co2_g`, `asap_co2_g`, `co2_saved_g` and summary `planned_co2_kg`, `asap_co2_kg`, `co2_saved_kg`, `co2_saved_pct`, `carbon_intensity_g_per_kwh`; the `carbon` objective never emits more CO₂ than `cost`, and the cost objective never costs more than the carbon schedule. All plans keep the same feasibility and safety envelope (per-phase headroom, 0 A or 6–32 A per EVSE). `GET /api/ai/plan`, `GET /api/ai/forecast`, `POST /api/ai/apply` and the static demo accept and validate `objective=cost|carbon|balanced`; the AI Planner view adds an objective selector, shows CO₂ savings and exports `carbon_g_kwh` in the CSV. Python and JavaScript planners are parity-tested across all three objectives.
- **Tests:** `tests/test_carbon_planner.py` adds 6 tests (intensity curve, safety/carbon/cost dominance across objectives, fallback validation, API validation, Python/JS parity, UI/demo wiring). Full standard suite: **301 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.91.0 Highlights (`v3.90.14` → `v3.91.0`)
- **OCPP 2.0.1 Security Profile 2 (`backend/ocpp_security.py`):** new software-only security helpers sign and verify station/contract certificates (`SignCertificate`, `Get15118EVCertificate`, `GetCertificateStatus`) and OCPP CALL frames with HMAC-SHA256 (`GRIDBALANCE_OCPP_SECRET`, falling back to the JWT/API secret). CSRs are validated (PEM or base64, size/control-character checks) before issuance; invalid CSRs return `Rejected` instead of an accepted fingerprint log.
- **Signed frames, skew checks and replay protection:** an optional 5th CALL-frame element (`{"alg":"HS256","timestamp":…,"nonce":…,"signature":…}`) is verified against the exact `uniqueId|action|timestamp|nonce|payloadHash`; frames older/newer than 300 s are rejected. A per-core bounded `ReplayGuard` rejects duplicate `uniqueId`s and replayed nonces with a `SecurityError` CALLERROR (`backend/ocpp_ws.py`). Setting `GRIDBALANCE_OCPP_REQUIRE_SIGNED=1` refuses unsigned frames; the default stays backward-compatible for the simulator and existing tests. New alerts are localized in `frontend/alert-tr.js`.
- **Hardware-free scale & fault-injection proof (`backend/scale_harness.py`, `scripts/scale_benchmark.py`, `docs/SCALE_REPORT.md`):** deterministic fleets of **100 / 500 / 1000 EVSEs** (mixed 1-phase/3-phase) run through the production `LoadBalancer` with base-load waves, 5% EVSE dropouts, 94 A surges and thermal/voltage derating (`78 °C`, `382 V`) every 13th cycle. All cases report **0 over-limit phase violations** and **0 bounds violations**, with p95 cycle latency `~2 ms` (100 EVSEs), `~47 ms` (500) and `~180 ms` (1000) — far inside the `2,000 ms` control budget. Regenerate with `uv run python scripts/scale_benchmark.py`; committed JSON evidence lives in `data/scale_benchmark.json`.
- **Tests:** `tests/test_scale_and_ocpp_security.py` adds 6 tests covering CSR/certificate round-trips, tamper/expiry detection, frame signature tamper/stale rejection, bounded replay guard, OCPP signed-only mode, certificate WS actions and the 500-EVSE safety envelope. Full standard suite: **295 passed, 2 skipped** (env-gated E2E), ruff/mypy clean.

## v3.90.14 Highlights (`v3.77.0` → `v3.90.14`)
- **Interactive 3D Substation Digital Twin (`v3.88.0`–`v3.90.0`):** isometric substation view (`frontend/digital-twin.js`) with photorealistic building and EV sprites, live plug/unplug cars, vehicle swap, per-bay amp caps, and in-twin controls for Solar `+15 A`, HVAC `60 A`, Fault Auto-Heal and Reset.
- **Guided Tours & Tutorials (`v3.80.0`–`v3.90.3`):** 1-click Fault Recovery, 5-step self-healing tour, a 9-step Turkish spotlight tutorial with directional arrows and live AI Q&A demo, plus a Presenter Notes HUD and `docs/JURY_QA.md` defence sheet.
- **Autonomous Self-Healing & Admin Override (`v3.77.0`–`v3.90.2`):** AI Ops Agent applies `reset_evse`, cap release (R8) and Auto-BESS recovery in Autopilot, alerts and OCPP frames carry one-click **AI Solve / AI Diagnose** actions, the Overview strip shows `100%` AI/Admin authority with an Auto-Fixes counter, and **Admin Override** (final say) is persisted and synced instantly in the UI.
- **Safety & Consistency Hardening (`v3.86.0`–`v3.90.6`):** modular `agent_rule_utils` / `evse-cards` split, per-EVSE manual caps, active-site feeder limit and safety margin applied across health, config, copilot, what-if and demo, multi-site derating never exceeds a low-rated site cap, duplicate control alerts removed, per-EVSE session throttle counting fixed, and simulator actions mirror local control-core state even without a live MQTT broker (`backend/sim_actions.py`).
- **TR polish (`v3.90.6`):** the AI Planner tab label fits the 390 px nav, EVSE minutes use `dk`, DLM pills read `DLM` / `Termal`, and fleet SoC shows `hazır` in Turkish.
- **Thread-safe database & tablet layout (`v3.90.7`):** public store methods serialize on one `RLock` (`backend/db_lock.py`) so concurrent dashboard polling no longer hits SQLite `InterfaceError` / HTTP 500, and the topbar wraps into two rows at `1024–1279 px` instead of overflowing sideways.
- **Live fault/reset parity (`v3.90.10`):** the virtual EVSE latches faults and reports `OFFLINE` telemetry until `clear_fault` (contactor cut, session kept), and Soft Reset (UI button + AI self-heal) sends `clear_fault` + `reconnect` to the edge instead of unplugging the vehicle — verified by the Docker MQTT stress test and a full live-stack browser run (fault → Clear Fault → Autopilot auto-heal, `≤ 99 A` throughout).
- **Turkish dynamic alerts (`v3.90.10`):** the alert feed, the Overview alert snippet and the OCPP console empty state now follow the Turkish UI language (`frontend/alert-tr.js`): fault, LWT/heartbeat, reset, contract, scenario, tariff, backup and site notices read in Turkish, while technical identifiers and unknown messages stay unchanged; English mode shows the original text.
- **Turkish label polish (`v3.90.11`):** the remaining static TR labels follow the language switch — DER `Sınır:` note and thermal/voltage badges (`TERMAL KORUMA`, `KISITLAMA >65°C`, `NOMİNAL`), WebSocket status pill (`Demo: Tarayıcı`), dataset badges (`Yüklendi… satır/aralık`), CO₂ trees count (`ağaç`), 24h scrubber `24s Oto / Duraklat`, sign-in and custom-EV modal labels, export links, print report header, insight tooltip and copilot offline hint; the alert translator also covers `OCPP SecurityEvent (...)` and the operator-less `AI schedule applied` message (85 Turkish alert rules render all 78 extracted backend/demo alert templates); and `applyLang` now dispatches the `langchange` event so fleet-flow, A/B compare, PWM scope and SHA-256 verification badges refresh immediately on toggle.
- **Turkish AI Agent insights (`v3.90.12`):** the AI Ops Agent card, topbar verdict, narrative line and floating AI status now show Turkish insight titles, rationales and action buttons (`frontend/agent-tr.js`) for all rules R0–R12 (healthy, voltage sag/swell, thermal guard, congestion, phase imbalance, BESS/solar, cap release, off-peak, offline recovery, plan infeasibility/savings, V2G); the decision log and action toasts are localized too, while English mode keeps the original text.
- **Turkish evidence & what-if polish (`v3.90.13`):** insight evidence lines read in Turkish (`boş kapasite (A)=53.5 · tıkanıklık riski=düşük`), the what-if sandbox shows Turkish verdict badges (`GÜVENLİ`/`DAR`/`İHLAL`), stat labels, notes and dispatch-mode options, outcome memory shows `(önsel)` and `%X (N kayıt)`, and the remaining English toasts (mode change, cap release, JSON copy, sign-in, substation switch, what-if unavailable) follow the UI language.
- **Deliverables refresh:** `deliverables/` (`GridBalance-IoT_Final_Report.pdf`, `GridBalance-IoT_Final_Presentation.pptx`, `GridBalance-IoT_COM473_Submission.zip`, `sunum.pdf`) and the five UI evidence screenshots were rebuilt from `v3.90.14` with the current 290-test statistics and the new translation-coverage/deliverables category counts; the deck also passes the OOXML validator cleanly after normalizing the template's `embeddedFont` child order, every content slide now carries the same footer/page number, and the deck/docs consistently cite 13 ranked AI Ops Agent rules (R0–R12).
- **v3.90.14 robustness (`v3.90.13` → `v3.90.14`):** MQTT ingress now validates `evse_id` extraction on telemetry/status topics and drops malformed topics; the control core ignores telemetry for unknown EVSE ids instead of polluting `evses`/`last_seen`, and the 6 s heartbeat watchdog defensively skips and cleans stale `last_seen` entries. 290 tests pass (`288` standard locally, 2 env-gated), ruff/mypy clean, PPTX validator clean.
- **Portable deliverable build:** the Pre-Presentation template is bundled at `deliverables/pre_presentation_template.pptx`, so `uv run python scripts/build_submission.py` regenerates the report, deck, ZIP and `sunum.pdf` from a clean clone without any absolute path or environment override.
- **TR translation coverage guard (`test_tr_translation_coverage.py`):** 5 regression tests keep the pattern tables honest — all 78 extracted backend/demo alert templates matched by 85 Turkish alert rules, every AI Ops Agent insight title/rationale/action from both Python and the static demo (13 rules each), and every `data-i18n` / `t()` key is checked against the Turkish translators, and English output must stay unchanged.
- **Protective throttle after mirrored surge (`v3.90.8`):** meter telemetry compares the measured base load with the base the last allocation used, so a locally mirrored `set_base_load` surge still triggers the immediate throttle — this fixes the real MQTT stress test (`114 A -> 99 A`) caught by the Docker E2E run.

## v3.76.0 Highlights (`v3.59.0` → `v3.76.0`)
- **Unified Topbar Autopilot & Autonomous V2G (`v3.59.0`–`v3.60.0`):** The topbar **Autopilot** toggle synchronizes DER Autopilot (`SoC-Priority + Auto-BESS + Thermal Guard`), AI Ops Agent `auto` mode, and automatic AI Planner EPDK ToU schedule syncing (`>= 15%` savings); autonomous V2G peak-shaving & pre-departure release protect the `<= 99 A` feeder while keeping vehicle SoC `> 25%`.
- **Floating AI Copilot & Substation Telemetry UI (`v3.61.0`–`v3.76.0`):** Added the persistent bottom-right **AI Copilot** bubble & compact slide-up drawer (`frontend/agent-fab.js`) across all views, upgraded every view (`Overview`, `Chargers & Control`, `Audit & Sessions` with dark OCPP console, clickable per-EVSE billing pills & live `SHA-256` ledger modal, and `AI Planner` with unstacked headroom curve, SoC progress bars, 4-stage pipeline, and interactive Target SoC / Urgency controls), plus full reactive `EN / TR` localization.
- **Interactive Hardware & Multi-Site Fidelity (`v3.68.0`–`v3.76.0`):** Added the **1-Click Guided Jury Demo Tour** (`frontend/jury-tour.js`), `?` keyboard shortcuts modal, **OCPP 1.6J / 2.0.1 Frame Filter** (`#ocpp-action-filter`), **24 h AI Plan CSV & JSON Exports**, clickable **4-Tier Feeder Meter & Control Core** inspectors showing live 400 V Modbus telemetry & **IEC 61851-1 1 kHz CP PWM %** per EVSE card, and instant **`site1 (100 A)` / `site2 (160 A)`** multi-substation switching across both FastAPI & GitHub Pages browser simulation.

## v3.57.0 Highlights
- **The agent panel is a chat (`v3.57.0`):** the old control board became a conversation. A single header line carries the autonomy switch (**Off / Shadow / Autopilot**) and the status pill, the agent speaks in bubbles (each one with confidence, severity, evidence and its **Apply** / **Dismiss** buttons), and a question you type becomes a right-aligned bubble with a left-aligned answer. The chat keeps the last eight turns and scrolls to the newest one.
- **The conversation survives a reload (`v3.57.0`):** the last eight question/answer turns are kept in `localStorage`, so a page refresh does not lose the thread; **Clear chat** in the Advanced drawer wipes both the transcript and the stored copy.
- **One Advanced drawer (`v3.57.0`):** the what-if sandbox, the fleet-cap and confidence badges, **Run analysis**, **Release fleet cap**, the outcome memory and the decision log now sit behind **Advanced: what-if, memory & decision log**, collapsed by default. The duplicate summary line became a screen-reader-only live region, so no sentence is printed twice.
- **Autopilot, without a repeat loop (`v3.57.0`):** the autonomy labels now read **Autopilot** (EN) and **Otopilot** (TR), and the hint states that the `6–32 A` and `≤ 99 A` limits still hold. Auto mode fingerprints each action and applies it at most once per five minutes (`AUTO_REPEAT_COOLDOWN_S`), so a 30-cycle run records one outcome per rule instead of twelve identical fleet caps and the BESS and plan rules get their turn. A mode chosen in the UI is stored in the new `agent_settings` table, so pressing **Autopilot** survives a restart; `GRIDBALANCE_AGENT_MODE` only sets the initial default (`shadow`) for a fresh database. The top-bar DER switch reads **DER Autopilot** to keep the two concepts apart.
- **Honest measurements (`v3.57.0`):** `R4-congestion` no longer offers a fleet cap equal to the live envelope (it is advice then, with the reason in the text), and the outcome score credits the headroom that a tighter envelope gives back, so a correct cap scores `0.00` instead of a penalty.
- **Deck screenshots from the app (`v3.57.0`):** `scripts/capture_ui_evidence.py` renders the four views from a running console into `deliverables/evidence/`, so the slides show the current interface and the build no longer needs a screenshot folder outside the repository.

## v3.56.0 Highlights
- **Agent memory & chat actions (`v3.56.0`):** `backend/agent_intent.py` scores intents instead of taking the first keyword match, and a bounded session store keeps the last subject, so follow-ups such as "peki 60 A?" or "what about it?" stay on the charger they came from. Memory fills gaps only — a question with its own keywords never inherits the previous one. Chat can change the site only with `allow_actions=true`, and every such request still passes the `6–32 A` / `<= 99 A` guardrails.
- **Apply / Dismiss in the UI (`v3.56.0`):** every Agent Lab answer that names an actionable insight carries **Apply** and **Dismiss** buttons, and each insight card has its own **Dismiss**. A dismissal is stored as a failed observation (`POST /api/agent/dismiss`), so a noisy rule slowly loses confidence; informational insights hide the buttons (`has_action: false`).
- **Learning on the monitoring stack (`v3.56.0`):** `/metrics` exports `gridbalance_agent_near_misses`, `_near_miss_gap{rule,metric}`, `_rule_quality{rule}`, `_rule_samples`, `_rule_success_rate` and always-present aggregates, so a fresh core still answers every scrape. `GridBalanceAgentRuleDegraded` and `GridBalanceAgentNearMissCluster` alert on them, and Grafana panels 13 (rule quality) and 14 (near misses) plot them.
- **Safe LLM narration (`v3.56.0`):** the optional OpenAI-compatible narration runs on one background worker with a TTL cache, so the 2 s control loop never waits for the network. The model receives the closed list of numbers it may quote, and any sentence with a number outside the telemetry payload is dropped and counted. `scripts/verify_llm_narration.py` checks a live endpoint end to end (worker, number guard, copilot rewrite) and exits `0` only when all of it passes.
- **24-hour agent simulation (`v3.56.0`):** `scripts/simulate_agent_day.py` runs the control core in memory for one day (4 chargers, 12 vehicles, evening peak) and prints safety, applied actions and the learned rule quality. It found two real defects: the congestion rule offered a fleet cap equal to the live envelope (a no-op), and the outcome score punished a correct cap for lowering the headroom that it also lowered. Both are fixed.

## v3.55.0 Highlights
- **AI Planner (`v3.55.0`):** a new **AI Planner** tab turns the next 24 hours into a concrete charging schedule. `backend/ml_forecaster.py` predicts the site base load with a ridge regression over 24 h Fourier features (3 harmonics) plus a decaying live-offset correction, trained offline by `scripts/train_baseload_model.py` into `data/ml_baseload_model.json`; leave-one-dataset-out validation over the campus, UCI/Kaggle and smart-home datasets gives a hybrid MAE of `10.94 A` against `16.70 A` for pure persistence at 12 h.
- **Predictive plan (`v3.55.0`):** `backend/smart_planner.py` places each vehicle's remaining kWh into the 48 half-hour slots on the cheapest EPDK ToU windows while honouring the IEC 61851-1 `6–32 A` window, the `<= 99 A` feeder headroom and each departure time. The response compares planned vs “charge immediately” cost (a single `Togg T10X` from `20%` to `80%` overnight: `66.6 TL` instead of `176.4 TL`, `62.2%` saving), lists per-vehicle feasibility and caps the planned peak.
- **REST + demo parity (`v3.55.0`):** `GET /api/ai/model`, `GET /api/ai/forecast` and `GET /api/ai/plan` (`window = asis | overnight | <hours>` what-if) are read-only and listed in `GET /api/system/endpoints`; the same math and UI run in the static GitHub Pages demo (`frontend/ai-view.js`, `ai-planner.js`, `ai-model.js`).
- **Operations wave (`v3.50.0` → `v3.54.0`):** S3-compatible offsite backup mirror (`POST /api/system/backup/offsite`), CI/CD pipelines (Docker build + production smoke, dependency review, tagged releases), database-backed leader election (`GET /api/leader`), verified restore drill (`scripts/restore_db.py`, `POST /api/system/restore`), versioned migration rollback (`POST /api/schema/rollback`) and SHA-256 backup checksums verified on restore.
- **Agent + plan integration (`v3.55.0`):** the AI Ops Agent now carries the predictive schedule in its context. `R11-plan-infeasible` warns (with a one-click **SoC-Priority** action) when the 24 h plan cannot reach every target SoC before departure, and `R12-plan-savings` reports the `>= 10%` saving available by waiting for a cheaper window; the bilingual copilot answers "When should the EVs charge overnight?" / "gece boyu şarj planı" through the same planner. Rules stay advisory, so the `6–32 A` / `<= 99 A` envelope is untouched.
- **Model governance & AI observability (`v3.55.0`):** `scripts/train_baseload_model.py` is now deterministic and records a SHA-256 digest of the training samples in the model card, with a test that regenerates the committed `data/ml_baseload_model.json` and fails if it drifts. `/metrics` gained `gridbalance_ai_plan_*` gauges (planned/asap cost, savings, peak, feasibility, shortfall) and `gridbalance_ai_model_mae_a`, wired into Prometheus alerts (`GridBalanceAIPlanInfeasible`, `GridBalanceAIPlanOverFeeder`, `GridBalanceAIModelDegraded`) and three Grafana panels.

## v3.49.0 Highlights
- **Alert delivery (`v3.49.0`):** `infra/monitoring/alertmanager.yml` routes every Prometheus alert by severity (critical repeats hourly, warnings grouped for 4h, critical inhibits same-component warnings) and posts Slack notifications when a webhook is set; the monitoring overlay starts Alertmanager on `:9093` with a persistent silences/notifications volume, and its entrypoint (`infra/monitoring/alertmanager-entrypoint.sh`) renders the webhook/channel from the environment and drops the Slack receiver when no webhook is configured, and Prometheus `alerting.alertmanagers` points at it.


## Production Deployment

Production mode is **fail-closed**: the process refuses to start unless authentication, token signing and CORS are explicitly configured.

```bash
cp .env.example .env   # fill in real values; .env is git-ignored
export GRIDBALANCE_ENV=production
export GRIDBALANCE_ADMIN_KEY="$(openssl rand -hex 24)"
export GRIDBALANCE_JWT_SECRET="$(openssl rand -hex 32)"
export GRIDBALANCE_CORS_ORIGINS="https://ops.example.com"
uv run uvicorn backend.main:app --host 0.0.0.0 --port 8000 --proxy-headers
```

- Unauthenticated REST **reads and writes**, `/ws` and production `/ocpp/*` streams are rejected when no keys exist; they never fall back to admin. Health and login probes stay public for orchestrators.
- `GET /api/health/ready` returns `503` when the database is unreachable, the 2 s control loop stalls (> 6 s without a cycle), or MQTT is down while `GRIDBALANCE_REQUIRE_MQTT=1` (the production default).
- A configured but unreachable `DATABASE_URL` **aborts startup** in production instead of silently falling back to a local SQLite file. When `DATABASE_URL` is empty, the core uses SQLite at `GRIDBALANCE_DB_PATH` (default `gridbalance.db`); backups and restores resolve the same path.
- MQTT v5 client authentication and TLS 1.3 come from `MQTT_USERNAME`, `MQTT_PASSWORD` and `MQTT_TLS_CA` (`shared/mqtt_config.py`); `MQTT_HOST` and `MQTT_PORT` select the broker.
- Interactive API docs are disabled in production unless `GRIDBALANCE_ENABLE_DOCS=1`.
- Every response carries `X-Request-ID` (incoming IDs are sanitized and echoed) and access logs include request id, method, path, status, duration and client. Set `GRIDBALANCE_LOG_JSON=1` for JSON log lines.
- The container image runs as an unprivileged `gridbalance` user and ships a `HEALTHCHECK` against `/api/health`; CI builds the image, smoke-tests it, and asserts production mode refuses to start without secrets.
- Write rate limits (`GRIDBALANCE_RATE_LIMIT_RPM`, default `300`) are stored in the shared database, so multiple uvicorn workers enforce one quota; `X-Forwarded-For` is honored behind a proxy.
- History is pruned hourly (`GRIDBALANCE_RETENTION_TELEMETRY_DAYS=7`, `SESSION_DAYS=365`, `AGENT_DAYS=90`; `0` disables) so the 2 s telemetry stream cannot fill the volume.
- Verified backups run automatically when `GRIDBALANCE_BACKUP_DIR` is set (`GRIDBALANCE_BACKUP_INTERVAL_HOURS=24`, `GRIDBALANCE_BACKUP_KEEP=7`, `GRIDBALANCE_BACKUP_GZIP=1`); admins can also trigger one with `POST /api/system/backup` and list retained archives with `GET /api/system/backups`.
- Every response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a restrictive `Permissions-Policy`; production adds HSTS. `/metrics` requires the same credentials as `/api/*` in production.
- Run **one control-core process**: every worker/replica starts its own 2 s loop and MQTT client, which would duplicate dispatch. The app logs a warning when `WEB_CONCURRENCY`/`UVICORN_WORKERS` is above 1.
- **Leader election (`v3.51.0+`):** when `GRIDBALANCE_LEADER_ELECTION=1` (default), replicas coordinate through a shared database lease so only the elected leader runs the control loop, MQTT client and scheduled tasks; followers serve the read-only API. Inspect state via `GET /api/leader`.
- **Restore drill (`v3.52.0+`):** `uv run python scripts/restore_db.py <backup> --target <db>` (or `POST /api/system/restore`) rebuilds a database from a verified backup archive.
- **Migration rollback (`v3.53.0+`):** `POST /api/schema/rollback` (admin) reverts tracked schema migrations to a target version.
- **Backup integrity (`v3.54.0+`):** every scheduled, on-demand and offsite archive records a SHA-256 digest and restores verify it before swapping the live database.
- **Offsite mirror (`v3.50.0+`):** when `GRIDBALANCE_BACKUP_S3_BUCKET` is configured, retained archives are pushed to an S3-compatible store; admins can also call `POST /api/system/backup/offsite` (aliases `/s3`, `/sync`) or `POST /api/system/backup/upload`.
- Terminate TLS at your ingress/reverse proxy (the container starts with `--proxy-headers`).

### Backups

```bash
# SQLite (online copy, integrity-checked, safe while the loop runs)
uv run python scripts/backup_db.py --output backups/gridbalance.db
uv run python scripts/backup_db.py --output backups/gridbalance.db.gz --gzip

# PostgreSQL (requires pg_dump; custom format, restore with pg_restore)
DATABASE_URL=postgresql://... uv run python scripts/backup_db.py --output backups/gridbalance.dump
```

Restore SQLite by stopping the core and replacing the database file; restore PostgreSQL with `pg_restore --clean --if-exists --dbname "$DATABASE_URL" backups/gridbalance.dump`.

Set `GRIDBALANCE_BACKUP_DIR=/var/backups/gridbalance` to let the control core write a timestamped, integrity-checked backup every `GRIDBALANCE_BACKUP_INTERVAL_HOURS` (default `24`) and prune archives beyond `GRIDBALANCE_BACKUP_KEEP` (default `7`). On-demand and inventory endpoints require the admin role:

```bash
curl -X POST -H "X-API-Key: $GRIDBALANCE_ADMIN_KEY" https://ops.example.com/api/system/backup
curl -H "X-API-Key: $GRIDBALANCE_ADMIN_KEY" https://ops.example.com/api/system/backups

Set `GRIDBALANCE_BACKUP_S3_BUCKET` (and credentials/endpoint) to mirror every retained archive to an S3-compatible store; admins can trigger `POST /api/system/backup/offsite` (aliases `/s3`, `/sync`) or upload the newest archive via `POST /api/system/backup/upload`.
```

## Enable TLS 1.3 & Per-Device Auth (Optional)

```bash
./infra/mosquitto/gen_certs.sh
mosquitto -c infra/mosquitto/mosquitto-tls.conf
```

## Validation Targets & Tests

* **0%** feeder limit exceedance ($\le 99\text{ A}$ on a $100\text{ A}$ breaker)
* **< 2.0 s** throttle response latency
* **> 90%** off-peak spare capacity utilization
* **< 6.0 s** offline charger LWT recovery

Run the full lint, type-check, and unit + E2E MQTT test suite:
```bash
uv run ruff check .
uv run mypy backend/ shared/ simulators/ edge_hw/ tests/ scripts/
uv run pytest -v
```
The MQTT stress test uses a system Mosquitto binary; without one, set `GRIDBALANCE_DOCKER_E2E=1` to run it through Docker. The headless browser E2E test runs when `GRIDBALANCE_BROWSER_E2E=1`.

## v3.48.0 Highlights
- **Operational alerting (`v3.48.0`):** `infra/monitoring/alerts.yml` ships Prometheus rules for scrape failure, database loss, MQTT disconnection, stalled control loops, the `99 A` managed-load ceiling, low headroom, breaker exceedance, and missing/stale backups; every rule only references series exported by `/metrics`.
- **Operational metrics (`v3.48.0`):** `/metrics` now also exports `gridbalance_up`, `gridbalance_database_up`, `gridbalance_mqtt_connected`, `gridbalance_control_loop_age_seconds`, `gridbalance_uptime_seconds`, `gridbalance_total_cycles`, `gridbalance_active_evses`, feeder limit/effective limit, and backup configured/age/count/interval gauges, so the bundled alerts and dashboards work without extra exporters.
- **Provisioned observability:** the `docker-compose.monitoring.yml` overlay mounts the alert rules and auto-provisions Grafana's Prometheus datasource plus the expanded GridBalance dashboard (loop age, MQTT/database state, backup age). Production scrapes must send an API key via `authorization.credentials_file` (template in `prometheus.yml`).
- **Version:** `v3.47.0` highlights below remain accurate for backups, headers and authentication.

## v3.47.0 Highlights
- **Operational backups (`v3.47.0`):** the control core now writes timestamped, integrity-checked backups automatically when `GRIDBALANCE_BACKUP_DIR` is set (interval, gzip and retention are env-driven), and admins can trigger a backup or inspect retained archives over `POST /api/system/backup` / `GET /api/system/backups`.
- **Response hardening (`v3.47.0`):** every response carries `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and `Permissions-Policy` headers (plus HSTS in production), and the Prometheus `/metrics` endpoint now requires authentication in production like the rest of the API.
- **Version:** `v3.57.0`; the `v3.46.0` agent highlights below remain accurate, and the agent now also reads the predictive schedule, keeps session memory, learns from dismissals, reports its near misses to Prometheus, and manages itself in **Autopilot** mode.
- **AI Ops Agent (`v3.46.0` → `v3.55.0`):** explainable perceive → reason → act agent (`backend/ai_agent.py` + `backend/agent_rules.py` + `backend/agent_actions.py`) that fuses the 5-minute load forecast, transformer thermal drift, voltage envelope, 3-phase imbalance, SoC fleet state and EPDK tariff tier into ranked recommendations with confidence scores and evidence. Autonomy modes `off / shadow / auto`, guardrailed actions (`set_fleet_cap`, BESS peak-shaving, Auto-BESS/thermal enablement, phase rebalancing, SoC-Priority switch, soft OCPP reset) hard-clamped to IEC 61851-1 `6–32 A` and `<= 99 A`, decision audit log (`/api/agent/log`), optional OpenAI-compatible narration (`GRIDBALANCE_LLM_BASE_URL`), live Web UI panel + Overview strip, and full static GitHub Pages parity (`frontend/agent-rules.js`, `frontend/agent-demo.js`). Two look-ahead rules (`R11-plan-infeasible`, `R12-plan-savings`) turn the 24 h predictive plan into an actionable insight, and the copilot gained a `plan` intent.
- **Agent Lab (`v3.46.0`):** read-only **what-if sandbox** (`POST /api/agent/whatif`, per-EVSE before/after simulation), **self-calibrating outcome memory** (`004_agent_outcomes`, `/api/agent/memory` shrinking rule confidence toward measured success, with a recent-outcome history and clear action in the UI), and **one-click apply** of a feasible simulated cap, and a deterministic bilingual **NL ops copilot** (`POST /api/agent/ask`, “Why is this recommended?”, “Cap the feeder at 70 A”) — all mirrored in the static GitHub Pages demo (`frontend/agent-lab.js`, `frontend/agent-copilot.js`).
- **Real-World Kaggle & UCI 24h Smart-Meter Replay** (`kW / W / MW` $\rightarrow$ `400 V` 3-phase Amperes), **Istanbul Campus 24h**, **EPDK 3-Time ToU** hour schedule (`22–06` off-peak, `17–22` peak, `62.2%` peak-vs-off-peak savings) & **TEİAŞ `0.42 kg CO₂/kWh`** factor.
- **Pure Light-Theme Animated Operator Console** (`390 px` mobile → `1080p+` full-viewport fluid layout) with sticky glassmorphic topbar, **Autopilot**, **SHA-256 Audit Integrity Badge**, animated **L1/L2/L3** load bars, topology wires, live **EPDK & Peak Shaving** Overview strip, **24h Time Scrubber + Auto-Play**, accessible `#action-toast` feedback, and grouped **`API JSON ▾`** modal inspector with one-click **Copy JSON**.
- **Auto-BESS, 3-Phase Auto-Balance & Bulk Fleet Control** (`Plug All / Unplug All`, `L1 / L2 / L3` imbalance monitor `> 20 A`, solar capture + 24h PV yield forecast, Modbus TCP meter bridge).
- **Full OCPP 1.6J & OCPP 2.0.1 Live Protocol Console & WebSocket** (`TriggerMessage`, `GetConfiguration`, `Reset`, `ChangeAvailability`, `UnlockConnector`, `ClearCache`, `BootNotification`, `Heartbeat`, `StatusNotification`, `SecurityEventNotification`, `TransactionEvent`, `GetVariables`, `SetVariables`, `NotifyReport`, Device Model JSON + EVSE card quick-switch & click-to-inspect modal), real EV fleet capacities (`88.5 / 60.0 / 52.0 / 60.4 kWh`), and modular SRP architecture (`<= 500` lines per source file across `backend/`, `simulators/`, `frontend/`).
- **Production hardening (`v3.46.0`):** `GRIDBALANCE_ENV=production` **fails startup** unless RBAC keys, `GRIDBALANCE_JWT_SECRET` and explicit CORS origins are configured; unauthenticated REST/WebSocket access is refused instead of defaulting to admin. Added `GET /api/health/ready` (DB + MQTT readiness, `503` when unhealthy), a single `APP_VERSION` source, a non-root container user with a Docker `HEALTHCHECK`, and a committed `.env.example` (`.env` is now git-ignored).
- **Live GitHub Pages Demo:** `https://coddiom.github.io/GridBalance/` (**290 / 290** automated tests passing with E2E/Docker enabled, `288` standard locally — up from the **135+** milestone at `v3.25.0`; Ruff + Mypy + Playwright + Mosquitto E2E Green CI)
- **Production & Hardware Readiness (v3.34.0):** HS256 RBAC (`viewer` / `operator` / `admin` via `/api/auth/login`), persistent multi-site switching (`/api/sites/{id}/activate`), ISO 15118 Plug & Charge OCPP 2.0.1 (`SignCertificate`, `Get15118EVCertificate`, `Authorize` eMAID), sliding-window write rate limiter (`429`), tracked `schema_migrations`, ESP32 1 kHz PWM C++ firmware (`edge_hw/esp32_cp_pwm.ino` + `platformio.ini`), and **149** total passing tests.
