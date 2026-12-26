# GridBalance-IoT — Jury Defense Q&A Shield (`v3.96.0`)

Concise, metric-backed English answers to the 10 most common technical questions during academic defense.

1. **What happens if the MQTT v5 broker or backend crashes mid-charge?**
   - Every EVSE edge controller runs an independent **6-second watchdog** (`simulators/evse_agent.py` in the virtual edge, `edge_hw/esp32_cp_pwm.ino` in the ESP32 firmware). If no control heartbeat arrives within 6 s, the charger autonomously fails safe to the **IEC 61851-1 6 A minimum** (or pauses), and MQTT Last Will & Testament (**LWT**) alerts the dashboard in **`< 0.5 s`**.

2. **Why is 6 A the minimum charging current in IEC 61851-1?**
   - Under IEC 61851-1, a Control Pilot (CP) 1 kHz PWM duty cycle of **10%** corresponds to **6 A** (`I = Duty% × 0.6`). Below 6 A, onboard EV chargers drop out of State C and abort the charging session; GridBalance therefore strictly enforces **`6 A – 32 A`** or clean pause (`0 A`).

3. **Does the system depend on OpenAI / internet access to operate?**
   - **No.** The 2-second closed-loop load balancer, 13-rule AI Ops Agent, Ridge+live ML forecaster, and bilingual EN/TR Copilot run **100% locally and deterministically** with zero internet dependency. OpenAI (`gpt-4o-mini`) is strictly an optional, hallucination-guarded Q&A narrator that rejects any fabricated number not grounded in live telemetry.

4. **How do you prevent AI hallucinations from causing unsafe breaker trips?**
   - Two independent guardrails: (1) Every AI action passes through a single deterministic executor clamped to **`6–32 A` per bay** and **`<= 99 A` total feeder cap** (`0.0%` exceedance across all stress tests); (2) `backend/agent_narration.py` validates every numeric token in LLM output against the live telemetry dictionary and rejects ungrounded replies.

5. **Can a human operator override the AI Autopilot?**
   - **Yes — final say always stays with the operator.** Clicking **Admin Override** (`POST /api/agent/override`) or setting a manual fleet cap locks the operator's decision so `R8-release-cap` never overwrites it, while still enforcing hard electrical safety bounds (`<= 99 A`).

6. **How does the system scale beyond 4 chargers?**
   - `backend/scale_harness.py` and `scripts/scale_benchmark.py` drive deterministic **100 / 500 / 1000 EVSE** fleets (mixed 1-phase/3-phase) through the production `LoadBalancer` with base-load waves, EVSE dropouts, 94 A surges and thermal/voltage derating. `docs/SCALE_REPORT.md` records **0 over-limit phase violations** and **0 bounds violations** on every cycle, with p95 cycle latency `~2 ms` (100 EVSEs), `~47 ms` (500) and `~180 ms` (1000) against the `2,000 ms` control SLA. The 100-EVSE latency SLA is also regression-tested in `tests/test_scale_and_integrity.py` and the 500-EVSE safety envelope in `tests/test_scale_and_ocpp_security.py`.

7. **How is audit log tampering detected?**
   - Every alert and operator/AI action is chained via **SHA-256 cryptographic hashes** (`prev_hash → hash`). `/api/audit/verify` recomputes the entire chain on demand and flags any single-byte modification immediately.

8. **Why support both OCPP 1.6J and OCPP 2.0.1?**
   - OCPP 1.6J (`SetChargingProfile`, `RemoteStartTransaction`, `Reset`) guarantees compatibility with existing commercial wallboxes, while OCPP 2.0.1 (`SecurityEventNotification`, `TransactionEvent`, `GetVariables`/`SetVariables`, ISO 15118 Plug & Charge) ensures future-proof security and device management. The WebSocket adapter enforces an OCPP 2.0.1 **Local Authorization List** (`SendLocalList`, `GetLocalListVersion`, `Authorize`): Full/Differential updates require a monotonically increasing version, tokens resolve to `Accepted` / `Blocked` / `Expired` / `Invalid`, and a blocked/expired token cannot start a `TransactionEvent`; `GRIDBALANCE_OCPP_REQUIRE_LOCAL_AUTH=1` rejects unlisted tokens even when the list is empty. Signed firmware management (`UpdateFirmware`, `FirmwareStatusNotification`) in `backend/ocpp_firmware.py` validates http(s) locations, dotted semantic versions, 64-char SHA-256 checksums and HMAC-SHA256 manifest signatures, rejects downgrades unless explicitly allowed, re-verifies the pending signature at install time, rejects malformed status transitions, and records per-EVSE version history. It also supports connector **reservations** (`ReserveNow`, `CancelReservation`, `ReservationStatusUpdate`) through `backend/ocpp_reservation.py`: a hold binds a connector to one token until its expiry, re-uses are bounded (500 holds, 7-day horizon, OCPP `Accepted`/`Occupied`/`Rejected`), expired holds are lazily released, and only the reserving token may `Authorize` or start a `TransactionEvent` on that connector (others receive `NotAtThisTime`); starting the session consumes the hold. It also implements full smart-charging profiles (`SetChargingProfile`, `ClearChargingProfile`, `GetChargingProfiles`, `GetCompositeSchedule`) in `backend/ocpp_smart_charging.py`: rates accept `A` or `W`, periods are converted to A, stack precedence is per purpose and the composite cap is the minimum across purposes (0 A pauses, 6–32 A cap), and the active cap is enforced by the load balancer without ever relaxing the feeder limit.

9. **How does the AI Planner save ~62% on charging costs?**
   - It combines a **Ridge Regression + live residual correction** base-load forecaster (validated via leave-one-dataset-out on 3 real Kaggle/campus datasets) with **Turkey's EPDK 3-tier Time-of-Use tariff** (`1.85 / 3.20 / 4.90 TL/kWh`), shifting flexible charging into off-peak night slots while guaranteeing departure SoC targets.

10. **What prevents a compromised EVSE from spoofing commands to another charger?**
    - Mosquitto v5 enforces **TLS 1.3** and **per-device topic ACLs** (`infra/mosquitto/acl.conf`): each EVSE can only publish telemetry to its own `evse/{id}/telemetry` topic and subscribe to its own `evse/{id}/command` topic—verified live in `tests/test_security_acl.py`. On the OCPP WebSocket path, `backend/ocpp_security.py` adds **Security Profile 2**: HMAC-SHA256 signed certificates (`SignCertificate`, `Get15118EVCertificate`, `GetCertificateStatus`) and optional signed CALL frames with timestamp-skew checks plus a bounded per-core replay guard that rejects duplicate `uniqueId`s/nonces with a `SecurityError`; `GRIDBALANCE_OCPP_REQUIRE_SIGNED=1` refuses unsigned frames.
