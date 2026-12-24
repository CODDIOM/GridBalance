# GridBalance-IoT — Jury Demo & Presentation Guide (COM473)

## 1. Quick Launch Options

### Option A: Local Demo (Fastest for Laptop Presentation)
```bash
uv sync --extra dev
uv run python scripts/run_demo.py
```
Open **http://127.0.0.1:8000** in your browser. Built with a Pure Light Theme (`390 px` mobile → `1080p+` desktop) optimized for high-contrast projector rooms.

### Option B: Full Docker Stack (Mosquitto v5 + TimescaleDB + Backend + Simulators)
```bash
docker compose up --build
```

---

## 2. 3-Minute Live Jury Demo Script

1. **Baseline & Topology:** Point out the 4-tier live flow (`Feeder Meter -> MQTT v5 / OCPP 1.6J & 2.0.1 -> EVSE #1–#4`) and the `100 A` radial gauge.
2. **Daytime Peak (`45 A` base + 3 EVs):** Click **Daytime Peak (45 A)**. Highlight that unmanaged charging would draw `141 A` (breaker trip), while GridBalance-IoT throttles each EVSE to `18.0 A` (`99.0 A` total, `0%` exceedance).
3. **HVAC Surge (`60 A` base) + DER Relief:** Click **HVAC Surge (60 A)** (`13.0 A` per EV). Then raise **Solar PV Offset** or **BESS Discharge** to show real-time headroom recovery.
4. **6 A IEC 61851-1 Floor & SoC Priority:** Click **6 A Floor Test (80 A)** and switch to **SoC-Priority** mode to show the highest-SoC vehicle pausing gracefully instead of violating the `6 A` pilot floor.
5. **MQTT v5 LWT Fail-Safe (`< 6 s`):** Click **Drop (LWT)** on any active EVSE card; show immediate `32 A` reservation release in the Alert Feed.
6. **OCPP 1.6J / 2.0.1 & Compliance Exports:** Click **OCPP 1.6** or **`2.0.1`** on any EVSE card to inspect live JSON profiles, trigger `BootNotification` / `Heartbeat` / `StatusNotification` / `SetVariables`, verify **`SHA-256: Valid`** audit integrity, and open **`API JSON ▾`** / `/metrics`.
7. **AI Planner (24h Forecast & 48-Slot Schedule):** Open the **AI Planner** view, show the `10.94 A` MAE forecast and `66.6 TL` vs `176.4 TL` (`62.2%` saving) plan, then click **Apply Plan** (`POST /api/ai/apply`) to sync EVSE schedules and OCPP caps.
8. **60-Second Stress Test:** Click **Run 60s Stress Test** to walk through all 4 stages automatically and display the **Zero Breaker Trips** summary banner.

---

## 3. Validation Targets
| Metric | Target | Result |
| :--- | :--- | :--- |
| Feeder Exceedance | `0%` ($\le 99\text{ A}$) | `0.0%` |
| Throttle Latency | `< 2,000 ms` | `< 1 ms` |
| Off-Peak Utilization | `> 90%` | `100.0%` |
| Offline LWT Recovery | `< 6.0 s` | `< 0.5 s` |
