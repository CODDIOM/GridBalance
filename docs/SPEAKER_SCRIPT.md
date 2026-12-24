# GridBalance-IoT — COM473 Sunum Konuşma Metni & Jüri Hazırlık Rehberi (`SPEAKER_SCRIPT.md`)

> **Toplam Süre:** ~8–10 Dakika (5 dk Slaytlar + 3 dk Canlı Demo + 2 dk Soru-Cevap)  
> **Sunum Dili:** İngilizce (Dr. Wasim Raad) — aşağıda her slayt için İngilizce konuşma metni ve Türkçe özet ipuçları verilmiştir.  
> **Kaynak:** Slayt sırası `docs/SLIDES.md` ile aynıdır (14 slayt). Birebir İngilizce sunum metni `deliverables/sunum.pdf` içindedir (`scripts/submission_sunum_pdf.py`).

---

## 1. Konuşmacı Dağılımı

| Slaytlar | Konuşmacı | Odak Alanı |
| :--- | :--- | :--- |
| **Slides 1–3, 7, 12–14** | **Berat Erol Çelik** *(Group Leader)* | Problem, adaptif dağıtım, uygulama güvenliği, AI Ops Agent, ölçek kanıtı ve sonuçlar |
| **Slides 4–6, 8–9** | **Umut Odabaş** | Üretim kapsamı, 4 katmanlı mimari, MQTT v5 güvenliği, DER/EPDK tarife, saha edge & protokoller |
| **Slides 10–11 & Live Demo** | **Elif Yaren Evin** *(+ Tüm Ekip)* | Gerçek veri replay, 4 görünümlü web konsolu, dijital ikiz, canlı demo ve 60s stres testi |

---

## 2. Slayt Bazlı Konuşma Metni (Slide-by-Slide)

### Slide 1 — Title & Team *(Berat · 20s)*
> *"Good afternoon Dr. Wasim and everyone. We are presenting **GridBalance-IoT**, our COM473 capstone project — a software-defined, web-enabled Smart EV Charging Load Balancing System with a 2-second closed loop, autonomous Autopilot, OCPP 2.0.1 and ISO 15118 support."*

### Slide 2 — Problem Statement *(Berat · 35s)*
> *"A typical commercial building has a **100 A per-phase** main feeder. During daytime, HVAC and building loads already consume **45 A**. If three 32 A EVs plug in together, demand reaches **141 A** — or **156 A** during an HVAC surge — and trips the breaker. A static 10 A cap instead wastes up to **60 A** of spare night capacity. GridBalance-IoT solves this in software."*

### Slide 3 — Adaptive Allocation *(Berat · 35s)*
> *"Every two seconds the balancer computes available headroom as $I_{\text{avail}} = \max(0, I_{\text{eff}}(T_{\text{tx}}) - I_{\text{net\_base}} - 1.0\text{ A})$ per phase (L1 / L2 / L3). EVs take the full 32 A at night, about 17 A in the daytime peak, and throttle to 13 A during an HVAC surge. Below the IEC 61851-1 **6 A floor**, it pauses the highest-SoC vehicle, and transformer heat above 65 °C derates the limit automatically."*

### Slide 4 — Production Scope *(Umut · 30s)*
> *"The final release is a complete stack: virtual edge agents beside real Modbus TCP meter polling and ESP32 1 kHz PWM firmware, MQTT v5, OCPP 1.6J / 2.0.1 and ISO 15118, SQLite or TimescaleDB persistence, and a four-view web console. All of it lives in one repository behind a green CI pipeline."*

### Slide 5 — System Architecture *(Umut · 40s)*
> *"Our architecture has four tiers. **Tier 1** is the edge: EVSE agents and the 400 V three-phase feeder meter, virtual in Python and supported on ESP32 / Raspberry Pi hardware. **Tier 2** is the Mosquitto MQTT v5 broker with TLS 1.3, per-device ACLs and Last Will and Testament. **Tier 3** is the FastAPI control core running the 2-second loop. **Tier 4** is the web operator console and Grafana."*

### Slide 6 — Security & Fail-Safe *(Umut · 35s)*
> *"Protocol-level safety is enforced at the broker. Per-device ACLs stop a charger from spoofing another unit's current limit, and MQTT v5 LWT releases a dropped charger's 32 A reservation in under **0.5 seconds**. Locally, the 6-second edge watchdog falls back to the safe IEC **6 A** minimum, and the **99 A** clamp protects the feeder even when the control core is unreachable."*

### Slide 7 — Application Security & Integrity *(Berat · 35s)*
> *"Above MQTT, the API uses HS256 RBAC with viewer, operator and admin roles, fail-closed production auth, request IDs and database-backed rate limits that answer floods with HTTP 429. Every control event enters a SHA-256 hash-chained audit table verified through `/api/audit/verify`, and backups are checksum-verified."*

### Slide 8 — Autopilot, DER & Tariff Engine *(Umut · 40s)*
> *"Autopilot closes the loop on DER and price. Transformer temperature heats and cools with feeder load, so protection engages above 65 °C; Auto-BESS stores midday Solar PV and discharges up to 20 A at congestion; and V2G feeds back up to 16 A. Our hybrid forecast reaches **10.94 A** MAE against 16.70 A persistence, and the 48-slot planner moves charging to cheap EPDK windows — one EV pays **66.6 TL** instead of **176.4 TL**, a **62.2%** saving."*

### Slide 9 — Field Edge & Protocols *(Umut · 35s)*
> *"On the hardware side, `modbus_meter.py` polls 3-phase smart meters over Modbus TCP FC 0x04, and the ESP32 firmware outputs IEC 61851-1 1 kHz PWM on GPIO 18. One WebSocket adapter negotiates both OCPP 1.6J and OCPP 2.0.1, including TransactionEvent and SetVariables, alongside ISO 15118 Plug & Charge."*

### Slide 10 — Real Data & Profile Replay *(Elif Yaren · 30s)*
> *"We validate against real demand curves using three Kaggle datasets: building load, EV sessions and solar generation. A 24-hour smart-meter replay drives the same engine as the live site — and the hour scrubber lets you jump to night, solar peak or evening peak instantly."*

### Slide 11 — Web Operator Console *(Elif Yaren · 60s–90s)*
> *"Our console has four full-viewport views. Overview shows the 100 A radial gauge, the unmanaged-versus-autopilot A/B compare and the 60-second stress test. Chargers & Control holds the EVSE cards, PWM oscilloscope and the **3D Substation Digital Twin**. AI Planner holds the forecast and 48-slot schedule. Audit & Sessions holds the session table, billing, live OCPP 1.6 / 2.0.1 console and SHA-256 verification. The layout was verified with Playwright at 2560×1440, 1920×1080 and 390×844."*

### Slide 12 — AI Ops Agent *(Berat · 40s)*
> *"The agent panel is a conversation, not a control board. The top recommendation arrives as a bubble with confidence, evidence and **Apply / Dismiss**, and operator questions get answers in the same thread in English or Turkish. Under it, **13 ranked rules** fuse forecast, thermal drift, voltage, imbalance, SoC fleet, tariff and the 24-hour plan. Every action passes one executor clamped to **6–32 A** per charger and **<= 99 A** on the feeder; Autopilot applies safe actions at most once per five minutes and learns from measured outcomes."*

### Slide 13 — Simulation & Scale Proof *(Berat · 35s)*
> *"This measured 60-second trace proves fail-safe behaviour. From idle 45 A, three 32 A EVs plug in at 10 seconds — unmanaged demand hits 141 A — and at 30 seconds a 15 A HVAC surge pushes it to 156 A. Throughout the whole run the managed curve stays under **99 A**, with **0.015 ms** average loop latency for 4 EVSEs and under **50 ms** across 100 mixed EVSEs."*

### Slide 14 — Verified Final Results *(Berat · 30s)*
> *"In summary, the suite has **290** automated tests — including 2 env-gated browser and Docker E2E tests — with **0.0%** breaker exceedance, **0.015 ms** loop latency, **100.0%** off-peak utilisation and under **0.5 s** LWT recovery. Everything runs locally in one command or on GitHub Pages, and the repository is live on GitHub. Thank you — we welcome your questions."*

*(Canlı Demo: Overview → **Run 60s Stress Test**; Chargers & Control → **Drop (LWT)** / Digital Twin; AI Planner → **Apply Plan**; Audit & Sessions → OCPP console ve SHA-256 doğrulama. Birebir İngilizce metin: `deliverables/sunum.pdf`.)*

---

## 3. Muhtemel Jüri Soruları & Kısa Cevaplar (Q&A)

* **S1: "Elektrik kesintisi veya internet kopmasında araçlar 32 A çekmeye devam ederse sigorta atmaz mı?"**
  * *Cevap:* Hayır. Hem broker tarafında **MQTT v5 LWT + 6s heartbeat timeout** ile offline aracın rezervasyonu `< 0.5 s` içinde düşürülür, hem de edge ajanı (`simulators/evse_agent.py`) backend'den 6 saniye komut alamazsa yerel olarak **IEC 61851-1 6 A güvenli moda** düşer.
* **S2: "Neden 6 A altına indiğinde tüm araçları kısmak yerine en yüksek SoC'li aracı durduruyorsunuz?"**
  * *Cevap:* **IEC 61851-1 Mode 3** standardına göre AC şarjda minimum pilot sinyali **6 A**'dir; 6 A altında PWM sinyali şarjı durdurur. Bu yüzden en dolu aracı (`paused_by_lb`) geçici olarak duraklatıp diğerlerinin kesintisiz şarj olmasını sağlıyoruz.
* **S3: "Gerçek donanıma nasıl bağlanabilir?"**
  * *Cevap:* `edge_hw/esp32_mqtt_node.py` ve `backend/ocpp_ws.py` (`ws://.../ocpp/{evse_id}`) sayesinde hem MQTT v5 destekli ESP32/Raspberry Pi düğümleri hem de gerçek OCPP 1.6J / 2.0.1 şarj istasyonları doğrudan sisteme bağlanabilir.

---

## 4. Sunum Öncesi 1 Dakikalık Kontrol Listesi
- [ ] **GitHub Pages Yedeği Açık:** `https://coddiom.github.io/GridBalance/` sekmede hazır (`Light` mod + `EN` veya `TR`).
- [ ] **Yerel Sunucu (Opsiyonel):** `uv run python scripts/run_demo.py` (`http://127.0.0.1:8000`) çalışıyor.
- [ ] **Zaman Tutma:** Slaytlar ~5 dk, Canlı Demo ~3 dk, Jüri Q&A ~2 dk.
