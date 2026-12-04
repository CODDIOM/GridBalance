# GridBalance-IoT — Jury Demo & Presentation Guide (COM473)

## 1. Quick Launch Options

### Option A: Local Demo (Fastest for Laptop Presentation)
```bash
uv sync --extra dev
uv run python scripts/run_demo.py
```
Open **http://127.0.0.1:8000** in your browser. Use the **Light/Dark** toggle in the top-right for bright projector rooms.

### Option B: Full Docker Stack (Mosquitto v5 + TimescaleDB + Backend + Simulators)
```bash
docker compose up --build
```

---

## 2. 3-Minute Live Jury Demo Script

1. **Baseline & Topology:** Point out the 4-tier live flow (`Feeder Meter -> MQTT v5 / OCPP 1.6 -> EVSE #1–#4`) and the `100 A` radial gauge.
2. **Daytime Peak (`45 A` base + 3 EVs):** Click **Daytime Peak (45 A)**. Highlight that unmanaged charging would draw `141 A` (breaker trip), while GridBalance-IoT throttles each EVSE to `18.0 A` (`99.0 A` total, `0%` exceedance).
3. **HVAC Surge (`60 A` base) + DER Relief:** Click **HVAC Surge (60 A)** (`13.0 A` per EV). Then raise **Solar PV Offset** or **BESS Discharge** to show real-time headroom recovery.
4. **6 A IEC 61851-1 Floor & SoC Priority:** Click **6 A Floor Test (80 A)** and switch to **SoC-Priority** mode to show the highest-SoC vehicle pausing gracefully instead of violating the `6 A` pilot floor.
5. **MQTT v5 LWT Fail-Safe (`< 6 s`):** Click **Drop (LWT)** on any active EVSE card; show immediate `32 A` reservation release in the Alert Feed.
6. **OCPP 1.6J & Compliance Exports:** Click **OCPP 1.6** on any EVSE to inspect the live `SetChargingProfile` JSON, and show **CSV** / **Audit JSON** / `/metrics` (Prometheus) endpoints.
7. **60-Second Stress Test:** Click **Run 60s Stress Test** to walk through all 4 stages automatically and display the **Zero Breaker Trips** summary banner.

---

## 3. Validation Targets
| Metric | Target | Result |
| :--- | :--- | :--- |
| Feeder Exceedance | `0%` ($\le 99\text{ A}$) | `0.0%` |
| Throttle Latency | `< 2,000 ms` | `< 1 ms` |
| Off-Peak Utilization | `> 90%` | `100.0%` |
| Offline LWT Recovery | `< 6.0 s` | `< 0.5 s` |
