# GridBalance-IoT — COM473 Capstone Presentation Deck (14 Slides)

Source of truth: `scripts/build_submission.py`. The presenter speech for each slide lives in
`scripts/submission_sunum_pdf.py` and ships as `deliverables/sunum.pdf`.

## Slide 1 — Title & Team (dark)
- **Title:** GridBalance-IoT: Smart EV Charging Load Balancing System
- **Course:** COM473 — Internet of Things and Industry 4.0 (Istanbul Aydın University)
- **Team:** Berat Erol Çelik (Leader / Architecture & Engine), Umut Odabaş (Simulators / MQTT / OCPP), Elif Yaren Evin (Web Console / Telemetry UI)

## Slide 2 — `01` Problem Statement
- Unmanaged charging (`3 × 32 A = 96 A`) plus daytime base load (`45 A`) reaches **`141 A`** and trips the **`100 A`** main breaker.
- A new transformer costs tens of thousands; software load balancing solves it in real time.

## Slide 3 — `02` Adaptive Allocation
- `I_avail = max(0, I_eff(T_tx) − I_net_base − 1.0 A)`, enforced per phase (`L1 / L2 / L3`).
- IEC 61851-1 `6 A` floor, departure-time urgency weighting and SoC-aware pause of the highest-SoC vehicle.

## Slide 4 — `03` Production Scope
- Full stack: edge hardware, broker, control core, console, observability and delivery pipeline in one repository.
- Target site: a four-bay car park behind one `100 A` feeder, reproduced by the virtual 4-bay lab and by the ESP32 / Modbus hardware in `edge_hw/`.

## Slide 5 — `04` System Architecture
- **Tier 1 (Edge):** virtual and physical EVSEs (`6–32 A`) plus the 400 V 3-phase feeder meter.
- **Tier 2 (Broker):** Mosquitto MQTT v5, QoS 1, TLS 1.3, per-device ACL, LWT.
- **Tier 3 (Control Core):** FastAPI 2 s closed loop, OCPP mapper and WS adapter, SQLite / TimescaleDB.
- **Tier 4 (Console):** four views — Overview, Chargers & Control, AI Planner, Audit & Sessions.

## Slide 6 — `05` Security & Fail-Safe
- Per-device ACLs stop current-limit spoofing; a lost LWT releases the `32 A` reservation in `< 0.5 s`.
- Edge watchdog (6 s) and the `99 A` clamp hold the feeder even when the control core is unreachable.

## Slide 7 — `06` Application Security & Integrity
- HS256 RBAC (`viewer` / `operator` / `admin`), fail-closed production auth, request IDs, database-backed rate limits.
- SHA-256 audit hash chain, hardened headers, authenticated `/metrics`, verified backups.

## Slide 8 — `07` Autopilot, DER & Tariff Engine
- Auto-thermal and auto-BESS control, rooftop solar PV, V2G discharge and EPDK three-time ToU.
- Hybrid forecast: ridge regression over 24 h Fourier features, `10.94 A` MAE vs `16.70 A` persistence at 12 h.
- The 48-slot planner moves energy into cheap windows: one EV at `66.6 TL` instead of `176.4 TL` (`62.2%` saving); advisory with one-click **Apply Plan** (`POST /api/ai/apply`) syncing EVSE schedules & OCPP caps.

## Slide 9 — `08` Field Edge & Protocols
- Modbus TCP (FC `0x04`) meter bridge, ESP32 `1 kHz` IEC 61851-1 PWM pilot, OCPP 1.6J and 2.0.1, ISO 15118 Plug & Charge.

## Slide 10 — `09` Real Data & Profile Replay
- Ingested Kaggle datasets: building load, EV charging sessions, solar generation.
- 24 h smart-meter replay drives the same engine as the live site, so every profile is reproducible.

## Slide 11 — `10` Web Operator Console (`v3.83.0`)
- Four full-viewport views with dynamic `100 A` / `160 A` substation gauge, clickable `Feeder Meter` / `Control Core` hardware inspectors (`IEC 61851-1 PWM %`), base-load slider, and dual 3-phase charts.
- **Unmanaged vs. Autopilot A/B Compare** modal, **Live Fleet Flow** arrival/departure simulator, 1-Click 5-Step Guided Demo Tour (`Overview → Chargers → Fault Self-Healing → AI Planner → OCPP/Copilot`), **Speaker Notes HUD** (`?presenter=1`), and live `Applied / Çözüm` counter.
- Verified by Playwright at `2560×1440`, `1920×1080` and `390×844`.

## Slide 12 — `11` AI Ops Agent (`v3.81.0`)
- The console shows the agent as a **conversation**: the top recommendation is a bubble with confidence, evidence and **Apply** / **Dismiss**; a typed question answers in the same thread (in English or Turkish, with optional hallucination-guarded `gpt-4o-mini` Q&A). The last eight turns survive a reload (`localStorage`), and **Clear chat** wipes them.
- **13 ranked rules + autonomous self-healing (`R10` OCPP `Reset`, `R8` cap release, `R7` solar capture) + V2G** fuse forecast, thermal drift, voltage, imbalance, SoC fleet, tariff and the 24 h plan; every action passes one executor clamped to `6–32 A` per charger, `SoC > 25%` V2G floor, and `<= 99 A` on the feeder.
- **Unified Autopilot** pairs DER controls (`SoC-Priority`, `Auto-BESS`, `Thermal Guard`) with agent `auto` execution (max once per 5 min cooldown), outcome-memory calibration, and Grafana panels 13–14.
- The mode chosen in the UI is stored in `agent_settings`, so a restart keeps Autopilot; `GRIDBALANCE_AGENT_MODE` only sets the default of a fresh database.

## Slide 13 — `12` Simulation & Scale Proof
- 60 s stress trace: idle `45 A` → three `32 A` EVs (`141 A` unmanaged) → `15 A` HVAC surge (`156 A` unmanaged); the managed curve never crosses `99 A`.
- `0.015 ms` average loop latency for 4 EVSEs and `< 50 ms` across 100 mixed EVSEs.

## Slide 14 — `13` Verified Final Results (dark)
- `243 / 243` automated tests passing (including 2 env-gated E2E/Docker tests), `0.0%` breaker exceedance, `0.015 ms` control latency, `100.0%` off-peak utilisation, `< 0.5 s` MQTT LWT recovery.
- Live demo: `https://coddiom.github.io/GridBalance/` · Repo: `https://github.com/CODDIOM/GridBalance`
