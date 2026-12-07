"""Build the academic COM473 Final Project Report HTML and render it to PDF via Chromium."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def render_final_report_pdf(assets: dict[str, Path], ui_screenshots: dict[str, Path] | Path, out_pdf: Path) -> Path:
    """Render an academic-grade multi-page A4 Final Project Report PDF."""
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_pdf.with_suffix(".html")

    logo_uri = assets["logo"].resolve().as_uri()
    arch_uri = assets["arch"].resolve().as_uri()
    stress_uri = assets["stress"].resolve().as_uri()
    kaggle_uri = assets["kaggle"].resolve().as_uri()
    if isinstance(ui_screenshots, dict):
        ui_overview_uri = ui_screenshots["overview"].resolve().as_uri()
        ui_chargers_uri = ui_screenshots["chargers"].resolve().as_uri()
        ui_audit_uri = ui_screenshots["audit"].resolve().as_uri()
    else:
        ui_overview_uri = ui_chargers_uri = ui_audit_uri = ui_screenshots.resolve().as_uri()
    sec_uri = assets["sec_acl"].resolve().as_uri() if "sec_acl" in assets else ""
    lwt_uri = assets["lwt_failsafe"].resolve().as_uri() if "lwt_failsafe" in assets else ""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>GridBalance-IoT · COM473 Capstone Final Project Report</title>
<style>
  @page {{
    size: A4;
    margin: 18mm 18mm 20mm 18mm;
    @bottom-left {{ content: "COM473 Capstone Project · Istanbul Aydin University"; font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
  }}
  @page :first {{
    margin: 0;
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Plus Jakarta Sans", "Segoe UI", Arial, sans-serif; color: #0f172a; line-height: 1.55; font-size: 10pt; }}
  .cover {{
    width: 210mm; min-height: 297mm; padding: 26mm 22mm;
    background: linear-gradient(155deg, #0f172a 0%, #0f2942 55%, #0d4b5e 100%);
    color: #f8fafc; display: flex; flex-direction: column; justify-content: space-between;
    page-break-after: always;
  }}
  .cover-top {{ display: flex; align-items: center; gap: 14px; border-bottom: 1px solid rgba(255,255,255,0.16); padding-bottom: 14px; }}
  .cover-top img {{ width: 52px; height: 52px; border-radius: 12px; }}
  .cover-top .uni {{ font-size: 10.5pt; font-weight: 700; letter-spacing: 0.04em; color: #5eead4; text-transform: uppercase; }}
  .cover-top .dept {{ font-size: 9.5pt; color: #cbd5e1; margin-top: 2px; }}
  .cover-hero {{ margin: 18mm 0 12mm 0; }}
  .cover-tag {{ display: inline-block; padding: 5px 12px; border-radius: 999px; background: rgba(20,184,166,0.18); border: 1px solid rgba(94,234,212,0.4); color: #5eead4; font-size: 9pt; font-weight: 700; margin-bottom: 14px; }}
  .cover h1 {{ font-size: 27pt; line-height: 1.18; font-weight: 800; letter-spacing: -0.02em; margin-bottom: 10px; }}
  .cover-sub {{ font-size: 12pt; color: #cbd5e1; max-width: 155mm; line-height: 1.5; }}
  .cover-metrics {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 16mm; }}
  .cm-card {{ background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.14); border-radius: 10px; padding: 11px 12px; }}
  .cm-val {{ font-size: 16pt; font-weight: 800; color: #5eead4; display: block; }}
  .cm-lbl {{ font-size: 8pt; color: #cbd5e1; margin-top: 2px; display: block; }}
  .cover-meta {{ border-top: 1px solid rgba(255,255,255,0.16); padding-top: 14px; display: grid; grid-template-columns: 1.3fr 1fr; gap: 14px; font-size: 9.5pt; }}
  .cover-meta h4 {{ font-size: 8.5pt; text-transform: uppercase; letter-spacing: 0.06em; color: #5eead4; margin-bottom: 6px; }}
  .cover-meta p {{ color: #e2e8f0; margin-bottom: 3px; }}

  h2 {{ font-size: 14pt; font-weight: 800; color: #0f172a; border-bottom: 2px solid #0d9488; padding-bottom: 4px; margin: 14px 0 8px 0; page-break-after: avoid; }}
  h3 {{ font-size: 11pt; font-weight: 700; color: #0369a1; margin: 10px 0 5px 0; page-break-after: avoid; }}
  p {{ margin-bottom: 7px; text-align: justify; }}
  ul {{ margin: 4px 0 8px 18px; }}
  li {{ margin-bottom: 4px; }}
  code {{ font-family: "JetBrains Mono", monospace; font-size: 8.6pt; background: #f1f5f9; padding: 1px 4px; border-radius: 4px; color: #0f172a; }}
  .eq-box {{ background: #f8fafc; border-left: 3.5px solid #0284c7; padding: 8px 12px; margin: 8px 0; border-radius: 0 8px 8px 0; font-family: "JetBrains Mono", monospace; font-size: 8.9pt; color: #0f172a; }}
  .callout {{ background: #f0fdfa; border: 1px solid #99f6e4; border-radius: 8px; padding: 9px 12px; margin: 8px 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 10px 0; font-size: 8.8pt; page-break-inside: avoid; }}
  th {{ background: #0f172a; color: #ffffff; text-align: left; padding: 6px 8px; font-weight: 700; }}
  td {{ border-bottom: 1px solid #e2e8f0; padding: 5.5px 8px; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  .pass {{ color: #0d9488; font-weight: 700; }}
  .fig {{ margin: 9px 0 11px 0; text-align: center; page-break-inside: avoid; }}
  .fig img {{ max-width: 100%; border: 1px solid #e2e8f0; border-radius: 8px; }}
  .fig-cap {{ font-size: 8.3pt; color: #475569; margin-top: 4px; font-style: italic; }}
  .page-break {{ page-break-before: always; }}
</style>
</head>
<body>

<section class="cover">
  <div class="cover-top">
    <img src="{logo_uri}" alt="GridBalance Logo" />
    <div>
      <div class="uni">Istanbul Aydın University · Faculty of Engineering</div>
      <div class="dept">Department of Computer Engineering · COM473 IoT &amp; Industry 4.0 Capstone Project</div>
    </div>
  </div>

  <div class="cover-hero">
    <span class="cover-tag">FINAL PROJECT REPORT · RELEASE v3.42.2</span>
    <h1>GridBalance-IoT:<br/>Closed-Loop Smart EV Charging Load Balancing System</h1>
    <p class="cover-sub">
      A 4-tier MQTT v5, OCPP 1.6J / 2.0.1, ISO 15118, and IEC 61851-1 dynamic load management platform with autonomous closed-loop Autopilot (Auto-Thermal, Auto-BESS, Auto-Phase Balance), Solar PV, V2G, real Kaggle telemetry, and a 3-view CPO SCADA cockpit.
    </p>
    <div class="cover-metrics">
      <div class="cm-card"><span class="cm-val">0.0%</span><span class="cm-lbl">Breaker Exceedance (&le; 99 A)</span></div>
      <div class="cm-card"><span class="cm-val">0.015 ms</span><span class="cm-lbl">Avg Control Loop Latency</span></div>
      <div class="cm-card"><span class="cm-val">100.0%</span><span class="cm-lbl">Off-Peak Capacity Utilization</span></div>
      <div class="cm-card"><span class="cm-val">150 / 150</span><span class="cm-lbl">Automated CI + E2E Tests</span></div>
    </div>
  </div>

  <div class="cover-meta">
    <div>
      <h4>Project Team &amp; Responsibilities</h4>
      <p><strong>Berat Erol Çelik</strong> (@BerattCelikk) — Group Leader; Architecture, Autopilot Engine &amp; Control Core</p>
      <p><strong>Umut Odabaş</strong> (@Umutodabass) — Virtual Edge Simulators, MQTT v5 Broker &amp; OCPP Mapping</p>
      <p><strong>Elif Yaren Evin</strong> (@yarenn-code) — 3-View CPO Web Console, Live Charts &amp; Alert UX</p>
    </div>
    <div>
      <h4>Deliverable &amp; Repository Metadata</h4>
      <p><strong>Submission Date:</strong> December 8, 2026</p>
      <p><strong>Repository:</strong> github.com/CODDIOM/GridBalance</p>
      <p><strong>Live Web Demo:</strong> coddiom.github.io/GridBalance/</p>
      <p><strong>Release Tag:</strong> v3.42.2 (150/150 CI + E2E Verified)</p>
    </div>
  </div>
</section>

<h2>Abstract &amp; Executive Summary</h2>
<p>
  Rapid Electric Vehicle (EV) adoption creates acute electrical bottlenecks behind existing commercial and university building feeders. When three Mode 3 AC chargers draw <code>32 A</code> simultaneously atop a typical daytime building load of <code>45 A</code>–<code>60 A</code>, total feeder demand surges to <code>141 A</code>–<code>156 A</code>, immediately tripping a standard <code>100 A</code> three-phase main circuit breaker. Upgrading physical transformers and distribution switchgear typically incurs tens of thousands of dollars in capital expenditure and lengthy utility permitting delays.
</p>
<p>
  <strong>GridBalance-IoT</strong> resolves this bottleneck purely through software-defined, standards-compliant closed-loop control. Operating on a <strong>2-second control cadence</strong> over <strong>MQTT v5</strong>, the FastAPI Control Core continuously ingests feeder meter telemetry and charger state, computes safe per-phase (<code>L1 / L2 / L3</code>) current budgets inside IEC 61851-1 Mode 3 bounds (<code>6 A–32 A</code>), and dispatches OCPP 1.6J / 2.0.1 charging limits with an immutable <code>1.0 A</code> safety margin (strictly enforcing <code>&le; 99.0 A</code>).
</p>
<div class="callout">
  <strong>Validated Outcome:</strong> Across live Docker Mosquitto E2E tests, 60-second surge stress tests, 100-EVSE scale benchmarks (<code>&lt; 50 ms</code> SLA), Chromium Playwright smoke tests, and three real Kaggle smart-meter/PV datasets, GridBalance-IoT achieves <strong>0.0% breaker exceedance</strong>, <strong>0.015 ms average allocation latency</strong>, <strong>100.0% off-peak utilization</strong>, and <strong>&lt; 0.5 s LWT offline recovery</strong>.
</div>

<h2>1. Problem Statement &amp; Engineering Objectives</h2>
<p>
  Uncontrolled EV supply equipment (EVSE) assumes infinite upstream transformer headroom. In Turkey, where commercial facilities also face time-differentiated electricity pricing under <strong>EPDK 3-Time ToU tariffs</strong> (Off-Peak <code>22:00–06:00</code> at <code>1.85 TL/kWh</code>, Standard <code>06:00–17:00</code> at <code>3.20 TL/kWh</code>, and Peak <code>17:00–22:00</code> at <code>4.90 TL/kWh</code>) and grid emissions average <code>0.42 kg CO₂/kWh</code> (TEİAŞ factor), uncoordinated daytime or evening charging drives both thermal trips and avoidable peak tariffs.
</p>
<table>
  <thead><tr><th>KPI Target</th><th>Proposal Requirement</th><th>Measured Engineering Result</th><th>Verification Method</th><th>Status</th></tr></thead>
  <tbody>
    <tr><td>Breaker Limit Exceedance</td><td><code>0.0%</code> (&le; 99.0 A on 100 A feeder)</td><td><code>0.0%</code> (max 99.0 A)</td><td>60s Stress &amp; Pytest E2E</td><td class="pass">PASS</td></tr>
    <tr><td>Throttle Response Latency</td><td><code>&lt; 2,000 ms</code> closed loop</td><td><code>0.015 ms</code> avg (algo) / <code>&lt; 50 ms</code> (100 EVSE)</td><td>Benchmark &amp; Scale Suite</td><td class="pass">PASS</td></tr>
    <tr><td>Off-Peak Spare Utilization</td><td><code>&gt; 90%</code> spare capacity usage</td><td><code>100.0%</code> (64 A / 64 A usable)</td><td>Off-Peak Test Case</td><td class="pass">PASS</td></tr>
    <tr><td>Offline EVSE LWT Recovery</td><td><code>&lt; 6.0 s</code> failure release</td><td><code>&lt; 0.5 s</code> (Mosquitto LWT)</td><td>Live Docker MQTT Test</td><td class="pass">PASS</td></tr>
  </tbody>
</table>

<h2>2. 4-Tier IoT System Architecture</h2>
<p>
  GridBalance-IoT enforces strict separation of concerns across four decoupled tiers, maintaining modular source files (&le; 500 lines each) statically checked by <code>ruff</code> and <code>mypy</code>:
</p>
<div class="fig">
  <img src="{arch_uri}" alt="4-Tier IoT Architecture" />
  <div class="fig-cap">Figure 1: GridBalance-IoT 4-Tier closed-loop architecture connecting edge telemetry, MQTT v5 security, FastAPI orchestration, and operator UI.</div>
</div>
<ul>
  <li><strong>Tier 1 — Virtual Edge &amp; Hardware-in-the-Loop (<code>simulators/</code>, <code>edge_hw/</code>):</strong> Async EVSE agents (#1–#4) enforce BMS CC/CV charging taper above 80% SoC, single/three-phase current draw, thermal limits, and V2G discharge. Hardware support includes <code>edge_hw/modbus_meter.py</code> (3-phase Modbus TCP FC <code>0x04</code> smart meter bridge) and <code>edge_hw/esp32_cp_pwm.ino</code> (<code>1 kHz</code> IEC 61851-1 LEDC PWM firmware with <code>platformio.ini</code>).</li>
  <li><strong>Tier 2 — Mosquitto MQTT v5 Broker (<code>infra/mosquitto/</code>):</strong> Configured with TLS 1.3 transport (<code>gen_certs.sh</code>), per-device ACL topic rules blocking spoofed EVSE commands, QoS 1 delivery, and 4-second keepalive Last Will and Testament (LWT) fault detection.</li>
  <li><strong>Tier 3 — FastAPI Control Core (<code>backend/</code>):</strong> Executes the 2 s Autopilot closed-loop phase-aware engine (<code>load_balancer.py</code>, <code>auto_bess</code>, <code>auto_thermal</code>, <code>auto_balance</code>), rolling congestion predictor (<code>forecaster.py</code>), charging session billing/tariff manager (<code>session_manager.py</code>), dual SQLite/TimescaleDB persistence with versioned <code>schema_migrations</code> and SHA-256 audit hash-chaining (<code>database.py</code>), plus OCPP 1.6J / 2.0.1 / ISO 15118 WebSocket endpoints.</li>
  <li><strong>Tier 4 — Web Operator Console &amp; Observability (<code>frontend/</code>, <code>infra/</code>):</strong> 3-view responsive Light-Theme SPA (<code>Overview</code>, <code>Chargers &amp; Control</code>, <code>Audit &amp; Sessions</code>) with zero-install GitHub Pages demo parity (<code>demo-sim.js</code>), Prometheus <code>/metrics</code>, and Grafana provisioning.</li>
</ul>

<div class="page-break"></div>

<h2>3. Mathematical Model &amp; Control Algorithms</h2>
<h3>3.1 Thermal &amp; Voltage-Sag Transformer Derating</h3>
<p>To protect aging building distribution transformers against overheating and grid brownouts, the effective feeder capacity <code>I_eff</code> dynamically scales down when transformer winding temperature exceeds <code>65 °C</code> or line-to-line voltage sags below <code>380 V</code>:</p>
<div class="eq-box">
  I_therm = max(60.0, I_nom - max(0.0, T_tx - 65.0))<br/>
  I_eff = max(60.0, I_therm * (V_grid / 400.0))  if V_grid &lt; 380.0  else I_therm
</div>

<h3>3.2 Net Base Load, DER Offsets &amp; Phase-Aware Water-Filling</h3>
<p>Distributed Energy Resources (rooftop Solar PV, stationary BESS, and bidirectional V2G EVs up to <code>16 A</code>) offset building base load before EV headroom is computed for every electrical phase <code>p &isin; {{L1, L2, L3}}</code>:</p>
<div class="eq-box">
  I_net_base = max(0.0, I_base - I_solar - I_bess - I_v2g)<br/>
  I_avail = max(0.0, I_eff - I_net_base - I_margin),   where I_margin = 1.0 A  =&gt;  I_total &le; 99.0 A<br/>
  &Sigma;<sub>i &isin; A_p</sub> I_i &le; I_avail   and   I_i &isin; {{0.0}} &cup; [6.0 A, 32.0 A]  (IEC 61851-1 Mode 3)
</div>
<p>
  If dividing <code>I_avail</code> across active EVs on any phase drops any charger below the <code>6.0 A</code> IEC 61851-1 minimum pilot floor, the highest-SoC vehicle on that constrained phase is temporarily placed in <code>paused_by_lb</code> (<code>0 A</code>) so lower-SoC or urgent-departure vehicles charge safely without oscillating relays. Remaining phase capacity is allocated via progressive water-filling using either <code>Equal</code> weights (<code>w_i = 1</code>) or <code>SoC-Priority</code> + departure urgency weights (<code>w_i = (105 - SoC_i) * priority_i * urgency_i</code>), floored to <code>0.1 A</code>.
</p>

<h3>3.3 Closed-Loop Autopilot: Auto-Thermal, Auto-BESS &amp; Dynamic EV Reactivity</h3>
<p>
  Rather than relying on manual operator overrides during live operation, GridBalance-IoT v3.42.2 engages an autonomous <strong>Closed-Loop Autopilot</strong> mode across three subsystems:
  (1) <strong>Auto-Thermal Guard (<code>auto_thermal</code>):</strong> transformer winding temperature dynamically evolves as a function of real-time feeder utilization and cooling rate, automatically throttling <code>I_eff</code> above <code>65 &deg;C</code>;
  (2) <strong>Auto-BESS Dispatch (<code>auto_bess</code>):</strong> stationary storage harvests midday Solar PV surplus and discharges up to <code>20.0 A</code> during evening congestion or <code>4.90 TL/kWh</code> EPDK peak intervals; and
  (3) <strong>Instant EV &amp; Base-Load Reactivity:</strong> plugging/unplugging any EVSE or adjusting building base load (<code>0–95 A</code>) immediately recomputes available EV capacity (<code>I_avail</code>) and redistributes per-charger DLM limits on the next cycle.
</p>

<h3>3.4 IEC 61851-1 1 kHz Control Pilot PWM Translation</h3>
<p>Both <code>edge_hw/esp32_mqtt_node.py</code> and <code>edge_hw/esp32_cp_pwm.ino</code> translate allocated current limits into standard IEC 61851-1 Table A.1 <code>1 kHz</code> duty cycles on GPIO 18:</p>
<div class="eq-box">
  Duty(%) = I_alloc / 0.6   for 6.0 A &le; I_alloc &le; 51.0 A   (6 A -&gt; 10.0%, 16 A -&gt; 26.7%, 32 A -&gt; 53.3%)<br/>
  Duty(%) = 100.0%          for I_alloc &lt; 6.0 A              (Pause / Standby pilot)
</div>

<h2>4. Security, Protocol &amp; Hardware Integration</h2>
<table>
  <thead><tr><th>Layer / Standard</th><th>Implemented Controls &amp; Capabilities</th><th>Verification Evidence</th></tr></thead>
  <tbody>
    <tr><td><strong>MQTT v5 Broker Security</strong></td><td>TLS 1.3 + username/password ACL rules isolating <code>evse/+</code> telemetry vs. read-only command topics.</td><td>Live Docker Mosquitto spoof block test</td></tr>
    <tr><td><strong>API RBAC &amp; Rate Limiting</strong></td><td>Stateless HS256 Bearer tokens (<code>viewer</code>, <code>operator</code>, <code>admin</code>), constant-time <code>X-API-Key</code>, WS <code>?token=</code> close-1008, sliding-window <code>429</code> limiter.</td><td><code>test_rbac_bearer_login_and_site_activation</code> &amp; <code>429</code> test</td></tr>
    <tr><td><strong>Tamper-Evident Audit Log</strong></td><td>SHA-256 hash-chained <code>audit_alerts</code> table with <code>X-Operator</code> attribution &amp; <code>/api/audit/verify</code> tamper check.</td><td>SQLite row tampering detection test</td></tr>
    <tr><td><strong>OCPP 1.6J / 2.0.1 / ISO 15118</strong></td><td>Dual subprotocol WS adapter: <code>SetChargingProfile</code>, <code>BootNotification</code>, <code>SecurityEventNotification</code>, <code>TransactionEvent</code>, <code>Get/SetVariables</code>, <code>NotifyReport</code>, <code>SignCertificate</code>, <code>Get15118EVCertificate</code>, <code>Authorize</code> (eMAID).</td><td>WS &amp; REST protocol test suites</td></tr>
    <tr><td><strong>Field Edge Drivers</strong></td><td>Modbus TCP FC <code>0x04</code> smart meter bridge (<code>modbus_meter.py</code>) &amp; ESP32 C++ LEDC PWM sketch (<code>esp32_cp_pwm.ino</code> + <code>platformio.ini</code>).</td><td>Local TCP Modbus server + <code>g++ -fsyntax-only</code> C++17 check</td></tr>
  </tbody>
</table>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0;page-break-inside:avoid;">
  <div class="fig" style="margin:0;"><img src="{sec_uri}" alt="MQTT Broker TLS 1.3 and ACL" /><div class="fig-cap">Figure 2a: Mosquitto TLS 1.3 &amp; per-device ACL topic isolation.</div></div>
  <div class="fig" style="margin:0;"><img src="{lwt_uri}" alt="6-Second LWT Fail-Safe" /><div class="fig-cap">Figure 2b: 6-second heartbeat &amp; LWT fail-safe recovery.</div></div>
</div>

<div class="page-break"></div>

<h2>5. Experimental Validation &amp; Real-World Kaggle Datasets</h2>
<h3>5.1 60-Second Feeder Surge Stress Test</h3>
<p>
  To prove feeder protection under adversarial conditions, the Control Core runs a reproducible 60-second stress trajectory (<code>scripts/generate_report.py</code>): <code>0–8 s</code> building idle (<code>45 A</code>), <code>10–28 s</code> three 32 A EVs plug in (unmanaged peak <code>141.0 A</code>), <code>30–44 s</code> building HVAC surges by <code>+15 A</code> to <code>60 A</code> (unmanaged severe fault <code>156.0 A</code>), and <code>46–58 s</code> one EV completes charging while two continue (<code>124.0 A</code> unmanaged).
</p>
<div class="fig">
  <img src="{stress_uri}" alt="60-Second Stress Test Chart" />
  <div class="fig-cap">Figure 2: Measured 60-second stress trajectory showing GridBalance-IoT clamping total feeder current strictly at &le; 99.0 A across 141 A and 156 A surge events.</div>
</div>

<h3>5.2 Real-World Kaggle Smart-Meter &amp; PV Ingestion</h3>
<p>
  Three public Kaggle datasets were downloaded via <code>kagglehub</code> and aggregated by <code>scripts/ingest_kaggle_datasets.py</code> into 400 V three-phase diurnal feeder profiles:
  (1) <code>uciml/electric-power-consumption-data-set</code> (2.07M minute readings, <code>household_power_consumption.txt</code>),
  (2) <code>anikannal/solar-power-generation-data</code> (<code>Plant_1_Generation_Data.csv</code> inverter AC curves), and
  (3) <code>taranvee/smart-home-dataset-with-weather-information</code> (<code>HomeC.csv</code>, 503k smart-home intervals).
</p>
<div class="fig">
  <img src="{kaggle_uri}" alt="Real Kaggle 24h Aggregate Profiles" />
  <div class="fig-cap">Figure 3: Real-world Kaggle 24-hour diurnal load &amp; Solar PV offset profiles replayed through GridBalance-IoT alongside EPDK Peak Tariff windows (17:00–22:00).</div>
</div>
<p>
  In addition, a 100-EVSE mixed 1-phase/3-phase scale benchmark (<code>test_100_evse_scale_and_latency_sla</code>) executes 50 consecutive <code>SoC-Priority</code> cycles in <code>&lt; 50 ms</code> per cycle—over <strong>40&times; faster</strong> than the <code>2,000 ms</code> closed-loop deadline—with zero phase-limit or IEC 61851-1 violations.
</p>

<div class="page-break"></div>

<h2>6. 3-View CPO Web Operator Console &amp; Quality Assurance (v3.42.2)</h2>
<p>
  Redesigned in a Nordic-Slate Light SCADA theme (<code>frontend/styles.css</code>), the 3-view Web Operator Console fills 100% of desktop viewports (<code>1920&times;1080</code> &amp; <code>2560&times;1440</code>) with zero dead space while remaining strictly overflow-free on <code>390&times;844</code> mobile screens. Interactive telemetry updates in real time both against the FastAPI backend and in zero-install static mode on GitHub Pages (<code>demo-sim.js</code>):
</p>
<ul>
  <li><strong>View 1 — Overview Cockpit:</strong> Features 4 KPI cards, a high-contrast 100 A feeder radial gauge (with Base Load / EV Load / EV Capacity &amp; interactive <code>0–95 A</code> Base Load slider), a dual-line load chart, clickable animated Flow Topology (<code>Feeder &rarr; Control Core &rarr; EVSE-1..4</code>), and 3 bottom Quick-Navigate Portal Cards with live mini-charts (<code>EV Fleet &amp; Chargers</code>, <code>DER &amp; Thermal Guard</code>, <code>Audit, Sessions &amp; CO<sub>2</sub></code>).</li>
  <li><strong>View 2 — Chargers &amp; Control:</strong> Provides 2-tab Scenario Stress &amp; DER Telemetry switching, 4 side-by-side EVSE bay cards with live <code>DLM Cap</code> badges, SoC/ETA bars, instant <code>Plug/Unplug EV</code> &amp; OCPP 1.6/2.0.1 modal triggers, and dual bottom charts (<code>Per-EVSE Current vs. OCPP Cap</code> and <code>3-Phase L1/L2/L3 Load &amp; Headroom Split</code>).</li>
  <li><strong>View 3 — Audit &amp; Sessions:</strong> Organized as a 2-column CPO cockpit pairing the energy/cost/CO<sub>2</sub> ledger (<code>EVSE-1..4</code> summary strip + pre-seeded active/completed sessions + live Financial Savings &amp; EVSE Power Mix charts) with the tamper-evident <code>SHA-256</code> Alert Feed, clickable OCPP 1.6J/2.0.1 protocol console, and <code>COM473 SLA 100% PASS</code> posture bars.</li>
</ul>
<div class="fig">
  <img src="{ui_overview_uri}" alt="Overview Cockpit View" />
  <div class="fig-cap">Figure 4a: Overview Cockpit — 100 A Feeder Gauge, Interactive Topology, Base Load Reactivity &amp; 3 Quick-Navigate Portal Cards.</div>
</div>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:8px 0 10px 0;page-break-inside:avoid;">
  <div class="fig" style="margin:0;">
    <img src="{ui_chargers_uri}" alt="Chargers & Control View" />
    <div class="fig-cap">Figure 4b: Chargers &amp; Control — 4-Bay DLM Cap Cards, Scenario Strip &amp; 3-Phase Load Charts.</div>
  </div>
  <div class="fig" style="margin:0;">
    <img src="{ui_audit_uri}" alt="Audit & Sessions View" />
    <div class="fig-cap">Figure 4c: Audit &amp; Sessions — 2-Column Cockpit, Savings/Power Charts, OCPP Console &amp; SLA 100% Posture.</div>
  </div>
</div>

<h2>7. Conclusion &amp; References</h2>
<p>
  GridBalance-IoT demonstrates that software-defined closed-loop load balancing can safely triple usable EV charging capacity behind a constrained <code>100 A</code> building feeder without capital switchgear upgrades. Every requirement from the COM473 Capstone specification—alongside autonomous closed-loop Autopilot, zero-trust RBAC, SHA-256 audit integrity, OCPP 2.0.1 / ISO 15118, Modbus TCP / ESP32 hardware drivers, real Kaggle dataset replay, and a responsive 3-view CPO Web Console—has been verified across <strong>150 passing automated tests</strong> (<code>pytest</code>, Playwright E2E, live Mosquitto Docker E2E, <code>ruff</code>, and <code>mypy</code>).
</p>
<ul>
  <li><strong>IEC 61851-1:2017:</strong> Electric vehicle conductive charging system — Control Pilot PWM signaling (<code>6 A–32 A</code>, <code>1 kHz</code> duty cycle).</li>
  <li><strong>Open Charge Alliance:</strong> OCPP 1.6 JSON &amp; OCPP 2.0.1 Smart Charging, Device Model, Security &amp; ISO 15118 Extensions.</li>
  <li><strong>OASIS MQTT v5.0:</strong> Quality of Service 1, Will Properties (LWT), and Topic ACL Isolation.</li>
  <li><strong>EPDK &amp; TEİAŞ:</strong> Republic of Turkey 3-Time ToU Tariff Windows &amp; Grid Carbon Emission Factor (<code>0.42 kg CO₂/kWh</code>).</li>
  <li><strong>UCI / Kaggle Datasets:</strong> Electric Power Consumption (<code>uciml</code>), Solar Power Generation (<code>anikannal</code>), Smart Home (<code>taranvee</code>).</li>
</ul>

</body>
</html>"""

    html_path.write_text(html, encoding="utf-8")
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        raise RuntimeError("google-chrome is required for HTML->PDF rendering")
    subprocess.run(
        [chrome, "--headless", "--disable-gpu", "--no-sandbox", f"--print-to-pdf={out_pdf}", "--no-pdf-header-footer", html_path.resolve().as_uri()],
        check=True,
        capture_output=True,
    )
    html_path.unlink(missing_ok=True)
    return out_pdf
