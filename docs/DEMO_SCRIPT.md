# GridBalance-IoT (`v3.16.0`) — COM473 Live Demo Script (3–5 Min)

## 1. Launch (Local or Zero-Install GitHub Pages)
- **Local:** `uv run python scripts/run_demo.py` $\rightarrow$ `http://127.0.0.1:8000`
- **Live GitHub Pages:** `https://coddiom.github.io/GridBalance/`

## 2. Step-by-Step Walkthrough
1. **Overview — Problem & Safety Bound (`0:00–1:00`):**
   - Point out the **100 A Building Feeder** radial gauge (`<= 99.0 A`), **Unmanaged Load** (`141 A` red alert), and **Breaker Exceedance: `0.0%` (`PASS`)**.
   - Highlight the **EPDK Live** & **Peak Shaving (`62.2%`)** strip.
2. **24h Real-Data Time Scrubber (`1:00–2:00`):**
   - Click **`03:00 Off-Peak`** (`1.85 TL/kWh`), **`12:00 Solar Peak`** (`27.4 A` PV offset), and **`19:00 Peak`** (`4.90 TL/kWh`) to show real-time Istanbul Campus 24h & EPDK 3-Time ToU adaptation.
3. **Chargers & Control — OCPP 1.6J & 60s Stress Test (`2:00–3:30`):**
   - Switch to **Chargers & Control**, trigger **SoC-Priority**, and run **60s Stress Test** to verify `0.0%` exceedance and `< 6.0 s` LWT recovery.
4. **Audit & Sessions — Export & PDF (`3:30–4:30`):**
   - Open **Audit & Sessions**, show per-EVSE TL billing, JSON/CSV exports (`/api/tariffs/epdk`, `/api/analytics/efficiency`, `/api/export/ocpp`), and click **PDF** for the print-ready executive report.
