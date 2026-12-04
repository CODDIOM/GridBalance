# GridBalance-IoT — 60-Second Stress Test & KPI Benchmark Report

Generated from `scripts/generate_report.py` using the production `LoadBalancer` engine (`100 A` breaker, `1 A` safety margin $\le 99.0\text{ A}$).

## Validation Targets vs. Measured Results

| KPI Target | Proposal Goal | Measured Result | Status |
| :--- | :--- | :--- | :--- |
| Feeder Limit Exceedance | `0%` ($\le 99\text{ A}$) | `0.0%` | ✅ PASS |
| Throttle Computation Latency | `< 2,000 ms` | `0.013 ms` avg | ✅ PASS |
| Off-Peak Night Utilization | `> 90%` | `100.0%` (`64 A / 64 A`) | ✅ PASS |
| Offline LWT Recovery | `< 6.0 s` | Verified `< 0.5 s` in E2E test | ✅ PASS |

## 60-Second Stress Test Summary

| Window | Scenario | Base Load | Unmanaged Total | GridBalance-IoT Total | Per-EV Limit |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `0s–8s` | Idle | `45.0 A` | `45.0 A` | `45.0 A` | `0.0 A` |
| `10s–28s` | 3 EVs Plug In | `45.0 A` | `141.0 A` (Breaker Trip) | `99.0 A` (Safe) | `18.0 A` (`12.47 kW`) |
| `30s–44s` | HVAC Surge | `60.0 A` | `156.0 A` (Severe Fault) | `99.0 A` (Safe) | `13.0 A` (`9.01 kW`) |
| `46s–58s` | 1 EV Full (2 EVs) | `60.0 A` | `124.0 A` (Overload) | `99.0 A` (Safe) | `19.5 A` (`13.51 kW`) |

Full 2-second time-series data: [`stress_test_report.csv`](./stress_test_report.csv).
