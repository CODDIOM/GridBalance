# GridBalance-IoT (`v3.16.0` → `v3.44.0` → `v3.46.0` → `v3.47.0` → `v3.48.0`) — COM473 Live Demo Script (3–5 Min)

## 1. Launch (Local or Zero-Install GitHub Pages)
- **Local:** `uv run python scripts/run_demo.py` $\rightarrow$ `http://127.0.0.1:8000`
- **Live GitHub Pages:** `https://coddiom.github.io/GridBalance/`

## 2. Step-by-Step Walkthrough
1. **Overview — Problem & Safety Bound (`0:00–1:00`):**
   - Point out the **100 A Building Feeder** radial gauge (`<= 99.0 A`), **Unmanaged Load** (`141 A` red alert), and **Breaker Exceedance: `0.0%` (`PASS`)**.
   - Highlight the **EPDK Live** & **Peak Shaving (`62.2%`)** strip.
2. **24h Real-Data Time Scrubber (`1:00–2:00`):**
   - Click **`03:00 Off-Peak`** (`1.85 TL/kWh`), **`12:00 Solar Peak`** (`27.4 A` PV offset), and **`19:00 Peak`** (`4.90 TL/kWh`) to show real-time Istanbul Campus 24h & EPDK 3-Time ToU adaptation.
3. **Chargers & Control — AI Ops Agent, OCPP 1.6J / 2.0.1 & 60s Stress Test (`2:00–3:30`):**
   - Open **AI Ops Agent**: leave it in **Shadow** to read the ranked recommendations (severity, confidence %, evidence), then switch to **Auto** and drag **Base Load** to `93 A` — the agent reserves a fleet cap (`<= 99 A`) and logs the decision in **Agent decision log**.
   - Use the **What-if sandbox** (cap `70 A`, BESS `10 A`, SoC-Priority) to preview the allocation without touching live state, open **Outcome memory** to show confidence recalibrating from measured outcomes, and ask the **copilot** “Why is this recommended?” or “How is evse-2 doing?”.
   - Trigger **SoC-Priority**, click **`2.0.1`** on any EVSE card to inspect its console, and run **60s Stress Test** to verify `0.0%` exceedance and `< 6.0 s` LWT recovery.
4. **Audit & Sessions — SHA-256, OCPP 2.0.1 & PDF (`3:30–4:30`):**
   - Open **Audit & Sessions**, point out **`SHA-256: Valid`**, run OCPP 2.0.1 `BootNotification` / `StatusNotification` / `SetVariables` / `Model JSON`, inspect **`API JSON ▾`** (with one-click **Copy JSON**), and click **PDF** for the print-ready executive report.
5. **Production Readiness & Hardware Highlights (`4:30–5:00`):**
   - Switch substations via **`#site-selector`**, sign in with **`🔒` Operator RBAC** (`HS256` Bearer token), and highlight `edge_hw/modbus_meter.py`, `edge_hw/esp32_cp_pwm.ino` (`1 kHz` PWM), and **ISO 15118** (`SignCertificate`, `Get15118EVCertificate`, `Authorize`).
