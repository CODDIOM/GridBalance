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

---

## 3. Validation & Test Results
- **Automated Test Suite (`GRIDBALANCE_DOCKER_E2E=1 uv run pytest -v`):** **64+ unit, API, OCPP WS, MQTT ACL security, UI/demo parity, and live Mosquitto E2E stress tests** pass with **0 skipped**.
- **v2.4.0 Additions:** Kaggle smart-meter CSV auto-converter, grid voltage sag/swell & thermal drift derating, Auto-BESS, 3-phase auto-balance, OCPP 1.6J live console, EV fleet presets, `CO₂` avoided & 30-day savings projection, and 100% GitHub Pages parity (`demo-sim.js`).
- **Reference Docs:** [`ARCHITECTURE.md`](./ARCHITECTURE.md), [`BENCHMARK_REPORT.md`](./BENCHMARK_REPORT.md), [`DEMO_GUIDE.md`](./DEMO_GUIDE.md), [`SLIDES.md`](./SLIDES.md).
