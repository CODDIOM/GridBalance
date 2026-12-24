# GridBalance-IoT — COM473 Sunum Konuşma Metni & Jüri Hazırlık Rehberi (`SPEAKER_SCRIPT.md`)

> **Toplam Süre:** ~8–10 Dakika (5 dk Slaytlar + 3 dk Canlı Demo + 2 dk Soru-Cevap)  
> **Sunum Dili:** İngilizce (Dr. Wasim Raad) — aşağıda her slayt için İngilizce konuşma metni ve Türkçe özet ipuçları verilmiştir.

---

## 1. Konuşmacı Dağılımı

| Slaytlar | Konuşmacı | Odak Alanı |
| :--- | :--- | :--- |
| **Slides 1–3, 5, 9–10** | **Berat Erol Çelik** *(Group Leader)* | Problem, KPI hedefleri, Load-Balancing matematiği, Test & CI sonuçları |
| **Slides 4, 6, 7** | **Umut Odabaş** | 4 Katmanlı Mimari, Virtual/Physical Edge, MQTT v5 (LWT/ACL), OCPP 1.6J & DER |
| **Slide 8 & Live Demo** | **Elif Yaren Evin** *(+ Tüm Ekip)* | 3 Sekmeli Web Konsol, Canlı Grafikler, 60s Stres Testi, CSV/Audit & Faturalama |

---

## 2. Slayt Bazlı Konuşma Metni (Slide-by-Slide)

### Slide 1 — Title & Team *(Berat · 20s)*
> *"Good afternoon Dr. Wasim and everyone. We are presenting **GridBalance-IoT**, our COM473 capstone project — a software-defined, web-enabled Smart EV Charging Load Balancing System. Our team consists of Umut Odabaş, Elif Yaren Evin, and myself, Berat Erol Çelik."*

### Slide 2 — Problem Statement *(Berat · 40s)*
> *"A typical commercial building has a **100 A per-phase** main feeder. During daytime, building loads already consume **45 A**. If three 32 A three-phase EVs plug in simultaneously, total demand jumps to **141 A** — tripping the main breaker. Conversely, locking chargers to a static 10 A cap wastes up to **60 A** of spare night capacity. Upgrading transformers is expensive; **GridBalance-IoT** solves this dynamically in software."*

### Slide 3 — System Objectives & KPIs *(Berat · 30s)*
> *"We benchmarked our system against four measurable targets: **0% feeder exceedance** (always $\le 99\text{ A}$ on a $100\text{ A}$ breaker), **under 2.0 seconds** throttle response latency, **over 90%** off-peak capacity utilization, and **under 6.0 seconds** offline charger recovery."*

### Slide 4 — 4-Tier IoT Architecture *(Umut · 45s)*
> *"Our architecture forms a 2-second closed loop across four tiers. **Tier 1** is the Edge: four IEC 61851-1 EVSE agents and a 400 V three-phase feeder meter — both virtualized in Python and supported on physical ESP32/Raspberry Pi nodes. **Tier 2** is our Mosquitto MQTT v5 broker with TLS 1.3, per-device ACLs, and Last Will and Testament. **Tier 3** is the FastAPI Control Core with OCPP 1.6J and dual-mode SQLite/TimescaleDB logging. **Tier 4** is our Web Operator Console."*

### Slide 5 — Dynamic Load-Balancing & Phase-Aware Math *(Berat · 45s)*
> *"Every two seconds, the controller computes available headroom as $I_{\text{avail}} = \max(0, I_{\text{eff}}(T_{\text{tx}}) - I_{\text{net\_base}} - 1.0\text{ A})$, including transformer thermal derating above 65 °C. It distributes current across phases **L1, L2, and L3** for both 1-phase and 3-phase EVs. If per-vehicle share drops below the **6 A IEC 61851-1 floor**, the engine pauses the highest-SoC vehicle (or least-urgent departure) so remaining cars charge safely."*

### Slide 6 — DER Integration: Solar PV, BESS & V2G *(Umut · 35s)*
> *"To further relieve grid stress, GridBalance-IoT integrates Distributed Energy Resources: rooftop **Solar PV**, stationary **BESS** discharge, and bidirectional **V2G** from parked EVs. Any sudden drop in solar or battery output triggers an immediate rebalance cycle to prevent transient breaker spikes."*

### Slide 7 — Industrial Protocols: MQTT v5 & OCPP 1.6J *(Umut · 40s)*
> *"Security and fail-safe handling are built into the protocol layer. Mosquitto enforces per-device topic ACLs so an EVSE cannot spoof another charger's command topic. Using **MQTT v5 LWT**, if a charger drops offline, its 32 A reservation is freed in under 0.5 seconds while the offline unit falls back to a safe 6 A default. Commands map directly to **OCPP 1.6J** `SetChargingProfile`, `RemoteStart/Stop`, `GetConfiguration`, and `Reset`."*

### Slide 8 — Live Demo & 60-Second Stress Test *(Elif Yaren · 2.5–3 dk)*
*Canlı Demo Akışı (`http://127.0.0.1:8000` veya `https://coddiom.github.io/GridBalance/`):*
1. **Overview Tab:** *"Here is our live 100 A radial gauge and topology flow. Currently in **Daytime Peak (45 A)**, unmanaged charging would hit **141 A**, while GridBalance-IoT caps total load at **99.0 A**."*
2. **60s Stress Test:** *"I'll click **Run 60s Stress Test** — notice the 4-stage stepper: Idle $\rightarrow$ 3 EVs (141 A prevented) $\rightarrow$ HVAC Surge (156 A prevented) $\rightarrow$ 1 EV Full, with 0 breaker trips."*
3. **Chargers & Control Tab:** *"Let's switch to **Chargers & Control**. I can click **Drop (LWT)** on EVSE-1 to trigger an immediate fail-safe release, inspect the live **OCPP 1.6** JSON profile, or adjust **Solar PV / BESS** sliders."*
4. **Audit & Sessions Tab:** *"Finally, in **Audit & Sessions**, we track per-session energy (`kWh`), real-time cost (`TL`), peak savings, and export compliance reports via **CSV** or **Audit JSON**."*

### Slide 9 — Benchmark & Test Results *(Berat · 30s)*
> *"Across our automated test suite — **290 unit, API, ACL security, AI Planner, autonomous V2G, agentic OCPP self-healing, Admin Override, hallucination-guarded `gpt-4o-mini` Q&A, Playwright UI, and live Mosquitto v5 E2E tests** — we achieved **0.0% exceedance**, **sub-millisecond** computation latency, **100% off-peak utilization**, and **green GitHub Actions CI** on every commit."*

### Slide 10–12 (14-Slide Deck Extensions: AI Planner, AI Ops Agent & Apply Schedule)
> *"Beyond reactive load sharing, **AI Planner** forecasts 24h net base load using Ridge/Fourier regression on 3 Kaggle datasets, plans 48 cheap-tariff slots, and lets operators click **Apply Plan** (`POST /api/ai/apply`) to sync departure schedules and OCPP caps. Alongside it, our **AI Ops Agent** provides conversational diagnostics and guardrailed **Off / Shadow / Autopilot** autonomy inside `<= 99 A`."*
*(Güncel 14 slaytlık birebir İngilizce sunum metni için bkz. `deliverables/sunum.pdf`.)*

### Slide 10 — Conclusion *(Berat · 20s)*
> *"GridBalance-IoT is ready to run locally with one command or via Docker Compose with TimescaleDB, Prometheus, and Grafana. Thank you — we are ready for your questions."*

---

## 3. Muhtemel Jüri Soruları & Kısa Cevaplar (Q&A)

* **S1: "Elektrik kesintisi veya internet kopmasında araçlar 32 A çekmeye devam ederse sigorta atmaz mı?"**
  * *Cevap:* Hayır. Hem broker tarafında **MQTT v5 LWT + 6s heartbeat timeout** ile offline aracın rezervasyonu anında düşürülür, hem de edge ajanı (`evse_agent.py`) backend'den 6 saniye komut alamazsa yerel olarak **IEC 61851-1 6 A güvenli moda** düşer.
* **S2: "Neden 6 A altına indiğinde tüm araçları kısmak yerine en yüksek SoC'li aracı durduruyorsunuz?"**
  * *Cevap:* **IEC 61851-1 Mode 3** standardına göre AC şarjda minimum pilot sinyali **6 A**'dir; 6 A altında PWM sinyali şarjı durdurur. Bu yüzden en dolu aracı (`paused_by_lb`) geçici olarak duraklatıp diğerlerinin kesintisiz şarj olmasını sağlıyoruz.
* **S3: "Gerçek donanıma nasıl bağlanabilir?"**
  * *Cevap:* `edge_hw/esp32_mqtt_node.py` ve `backend/ocpp_ws.py` (`ws://.../ocpp/{evse_id}`) sayesinde hem MQTT v5 destekli ESP32/Raspberry Pi düğümleri hem de gerçek OCPP 1.6J şarj istasyonları doğrudan sisteme bağlanabilir.

---

## 4. Sunum Öncesi 1 Dakikalık Kontrol Listesi
- [ ] **GitHub Pages Yedeği Açık:** `https://coddiom.github.io/GridBalance/` sekmede hazır (`Light` mod + `EN` veya `TR`).
- [ ] **Yerel Sunucu (Opsiyonel):** `uv run python scripts/run_demo.py` (`http://127.0.0.1:8000`) çalışıyor.
- [ ] **Zaman Tutma:** Slaytlar ~5 dk, Canlı Demo ~3 dk, Jüri Q&A ~2 dk.
