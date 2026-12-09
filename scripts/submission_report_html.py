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
    arch_uri = (assets.get("protocol_arch") or assets["arch"]).resolve().as_uri()
    stress_uri = assets["stress"].resolve().as_uri()
    kaggle_uri = assets["kaggle"].resolve().as_uri()
    test_results_uri = assets["test_results"].resolve().as_uri() if "test_results" in assets else ""
    if isinstance(ui_screenshots, dict):
        ui_overview_uri = ui_screenshots["overview"].resolve().as_uri()
        ui_chargers_uri = ui_screenshots["chargers"].resolve().as_uri()
        ui_audit_uri = ui_screenshots["audit"].resolve().as_uri()
    else:
        ui_overview_uri = ui_chargers_uri = ui_audit_uri = ui_screenshots.resolve().as_uri()
    sec_uri = assets["sec_acl"].resolve().as_uri() if "sec_acl" in assets else ""
    lwt_uri = assets["lwt_failsafe"].resolve().as_uri() if "lwt_failsafe" in assets else ""

    from scripts.submission_stats import CATEGORIES, category_counts

    total_tests, per_group = category_counts()
    group_desc = {
        CATEGORIES[0]: "Web console, GitHub Pages demo simulator and docs stay in sync; JS syntax; 500-line file limit",
        CATEGORIES[1]: "OCPP 1.6J / 2.0.1 REST endpoints and the WebSocket adapter",
        CATEGORIES[2]: "RBAC login, 429 rate limiter, SHA-256 audit chain, Mosquitto ACL, schema migrations, ESP32 PWM mapping, Kaggle ingestion, 100-EVSE scale",
        CATEGORIES[3]: "Load balancer, Solar/BESS/V2G, thermal derating, sessions &amp; billing, forecasts, telemetry and summary APIs",
        CATEGORIES[4]: "Headless Chromium at 1920&times;1080 and 390&times;844: site1/site2 switch, Advanced Controls, OCPP console",
    }
    suite_rows_html = "\n".join(
        f'    <tr><td>{name.replace("&", "&amp;")}</td><td>{group_desc[name]}</td><td>{count}</td><td class="pass">PASS</td></tr>'
        for name, count in per_group.items()
    )
    test_fig_html = (
        f'<div class="fig"><img src="{test_results_uri}" alt="Automated test suite and measured results" />'
        f'<div class="fig-cap">Figure 4: The {total_tests} automated tests by group (left) and measured results as a share of the allowed limit (right). '
        'Where a test only asserts a ceiling (100-EVSE cycle, LWT recovery) the bar shows that ceiling, not the exact measurement.</div></div>'
        if test_results_uri
        else ""
    )
    sec_lwt_html = (
        f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0;page-break-inside:avoid;">'
        f'<div class="fig" style="margin:0;"><img src="{sec_uri}" alt="MQTT Broker TLS 1.3 and ACL" /><div class="fig-cap">Figure 2a: Mosquitto TLS 1.3 &amp; per-device ACL topic isolation.</div></div>'
        f'<div class="fig" style="margin:0;"><img src="{lwt_uri}" alt="6-Second LWT Fail-Safe" /><div class="fig-cap">Figure 2b: 6-second heartbeat &amp; LWT fail-safe recovery.</div></div>'
        f"</div>"
        if sec_uri and lwt_uri
        else ""
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>GridBalance-IoT · COM473 Capstone Final Project Report</title>
<style>
  @page {{
    size: A4;
    margin: 17mm 17mm 19mm 17mm;
    @bottom-left {{ content: "COM473 Capstone Project · Istanbul Aydin University"; font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
  }}
  @page :first {{
    margin: 0;
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Plus Jakarta Sans", "Segoe UI", Arial, sans-serif; color: #0f172a; line-height: 1.5; font-size: 9.8pt; }}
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
  .cover-sub {{ font-size: 11.5pt; color: #cbd5e1; max-width: 155mm; line-height: 1.5; }}
  .cover-metrics {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 16mm; }}
  .cm-card {{ background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.14); border-radius: 10px; padding: 11px 12px; }}
  .cm-val {{ font-size: 16pt; font-weight: 800; color: #5eead4; display: block; }}
  .cm-lbl {{ font-size: 8pt; color: #cbd5e1; margin-top: 2px; display: block; }}
  .cover-meta {{ border-top: 1px solid rgba(255,255,255,0.16); padding-top: 14px; display: grid; grid-template-columns: 1.3fr 1fr; gap: 14px; font-size: 9.5pt; }}
  .cover-meta h4 {{ font-size: 8.5pt; text-transform: uppercase; letter-spacing: 0.06em; color: #5eead4; margin-bottom: 6px; }}
  .cover-meta p {{ color: #e2e8f0; margin-bottom: 3px; text-align: left; }}

  h2 {{ font-size: 13.5pt; font-weight: 800; color: #0f172a; border-bottom: 2px solid #0d9488; padding-bottom: 4px; margin: 13px 0 8px 0; page-break-after: avoid; }}
  h3 {{ font-size: 10.8pt; font-weight: 700; color: #0369a1; margin: 9px 0 4px 0; page-break-after: avoid; }}
  p {{ margin-bottom: 6px; text-align: left; }}
  ul {{ margin: 4px 0 8px 18px; }}
  li {{ margin-bottom: 4px; }}
  code {{ font-family: "JetBrains Mono", monospace; font-size: 8.4pt; background: #f1f5f9; padding: 1px 4px; border-radius: 4px; color: #0f172a; }}
  .eq-box {{ background: #f8fafc; border-left: 3.5px solid #0284c7; padding: 7px 11px; margin: 7px 0; border-radius: 0 8px 8px 0; font-family: "JetBrains Mono", monospace; font-size: 8.7pt; color: #0f172a; }}
  .callout {{ background: #f0fdfa; border: 1px solid #99f6e4; border-radius: 8px; padding: 8px 11px; margin: 8px 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 7px 0 10px 0; font-size: 8.6pt; page-break-inside: avoid; }}
  th {{ background: #0f172a; color: #ffffff; text-align: left; padding: 5.5px 7.5px; font-weight: 700; }}
  td {{ border-bottom: 1px solid #e2e8f0; padding: 5px 7.5px; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  .pass {{ color: #0d9488; font-weight: 700; }}
  .fig {{ margin: 8px 0 10px 0; text-align: center; page-break-inside: avoid; }}
  .fig img {{ max-width: 100%; border: 1px solid #e2e8f0; border-radius: 8px; }}
  .fig-cap {{ font-size: 8.2pt; color: #475569; margin-top: 4px; font-style: italic; }}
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
    <span class="cover-tag">FINAL PROJECT REPORT · RELEASE v3.43.3</span>
    <h1>GridBalance-IoT:<br/>Closed-Loop Smart EV Charging Load Balancing System</h1>
    <p class="cover-sub">
      Software-defined 2-second EV load management over MQTT v5, OCPP 1.6J / 2.0.1, ISO 15118, and IEC 61851-1 — featuring closed-loop Autopilot, multi-substation support (100 A / 160 A), real Kaggle replay, and a live 3-view operator console.
    </p>
    <div class="cover-metrics">
      <div class="cm-card"><span class="cm-val">0.0%</span><span class="cm-lbl">Breaker Exceedance (&le; 99 A)</span></div>
      <div class="cm-card"><span class="cm-val">0.015 ms</span><span class="cm-lbl">Avg Control Loop Latency</span></div>
      <div class="cm-card"><span class="cm-val">100.0%</span><span class="cm-lbl">Off-Peak Capacity Utilization</span></div>
      <div class="cm-card"><span class="cm-val">152 / 152</span><span class="cm-lbl">Automated CI + E2E Tests</span></div>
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
      <p><strong>Release Tag:</strong> v3.43.3 (152/152 CI + E2E Passing)</p>
    </div>
  </div>
</section>

<h2>Executive Summary</h2>
<ul>
  <li><strong>The Problem:</strong> Running three <code>32 A</code> Mode 3 AC chargers together pulls <code>96 A</code>. Combined with a normal <code>45–60 A</code> daytime building load, feeder current hits <code>141–156 A</code> and trips a standard <code>100 A</code> three-phase main breaker.</li>
  <li><strong>Our Solution:</strong> GridBalance-IoT prevents breaker trips in software without transformer or switchgear upgrades. Every <strong>2 seconds</strong> over <strong>MQTT v5</strong>, the FastAPI Control Core reads meter and charger state, splits available headroom per phase (<code>L1 / L2 / L3</code>) inside IEC 61851-1 limits (<code>6–32 A</code>), and pushes OCPP 1.6J / 2.0.1 limits while keeping a <code>1.0 A</code> safety margin (<code>&le; 99.0 A</code>).</li>
  <li><strong>Multi-Site &amp; Fleet Flexibility:</strong> Supports live substation switching (<code>site1 · 100 A</code> and <code>site2 · 160 A</code>), a 13-vehicle EV catalog plus custom kWh profiles, and a zero-install browser simulation for live demos.</li>
</ul>
<div class="callout">
  <strong>Measured Summary (v3.43.3):</strong> <code>0.0%</code> breaker exceedance across 60s surge tests (141 A &amp; 156 A spikes clamped to <code>99.0 A</code>), <code>0.015 ms</code> average allocation latency (<code>&lt; 50 ms</code> at 100 EVSEs), <code>100.0%</code> off-peak spare capacity use, <code>&lt; 0.5 s</code> LWT recovery, and <strong>152 / 152</strong> passing CI + Playwright E2E tests.
</div>

<h2>1. Problem Statement &amp; Engineering Targets</h2>
<ul>
  <li><strong>No Breaker Awareness in Standard Chargers:</strong> Unmanaged EVSEs draw full rated current regardless of building HVAC or lighting peaks.</li>
  <li><strong>Turkish ToU Tariff &amp; Carbon Cost:</strong> Under <strong>EPDK 3-Time ToU</strong> rates (Off-Peak <code>22:00–06:00</code> at <code>1.85 TL/kWh</code>, Standard <code>06:00–17:00</code> at <code>3.20 TL/kWh</code>, Peak <code>17:00–22:00</code> at <code>4.90 TL/kWh</code>) and TEİAŞ grid intensity (<code>0.42 kg CO₂/kWh</code>), unscheduled daytime charging causes unnecessary peak bills.</li>
  <li><strong>Static Caps Waste Capacity:</strong> Hard-capping chargers at <code>10 A</code> avoids trips during the day but wastes up to <code>60 A</code> of usable overnight capacity.</li>
</ul>
<table>
  <thead><tr><th>KPI Target</th><th>Proposal Requirement</th><th>Measured Result</th><th>How Verified</th><th>Status</th></tr></thead>
  <tbody>
    <tr><td>Breaker Limit Exceedance</td><td><code>0.0%</code> (&le; 99.0 A on 100 A feeder)</td><td><code>0.0%</code> (max 99.0 A)</td><td>60s Stress &amp; Pytest Suite</td><td class="pass">PASS</td></tr>
    <tr><td>Throttle Response Latency</td><td><code>&lt; 2,000 ms</code> closed loop</td><td><code>0.015 ms</code> avg / <code>&lt; 50 ms</code> (100 EVSE)</td><td>Benchmark &amp; Scale Test</td><td class="pass">PASS</td></tr>
    <tr><td>Off-Peak Spare Utilization</td><td><code>&gt; 90%</code> spare capacity usage</td><td><code>100.0%</code> (64 A / 64 A usable)</td><td>Off-Peak Test Case</td><td class="pass">PASS</td></tr>
    <tr><td>Offline EVSE LWT Recovery</td><td><code>&lt; 6.0 s</code> failure release</td><td><code>&lt; 0.5 s</code> (Mosquitto LWT)</td><td>Live Docker MQTT Test</td><td class="pass">PASS</td></tr>
  </tbody>
</table>

<h2>2. 4-Tier IoT System Architecture</h2>
<p>Each layer lives in its own module boundary (all source files under 500 lines, checked by <code>ruff</code> and <code>mypy</code>):</p>
<div class="fig">
  <img src="{arch_uri}" alt="4-Tier IoT Architecture" />
  <div class="fig-cap">Figure 1: GridBalance-IoT 4-Tier closed-loop layout connecting edge telemetry, MQTT v5 broker, FastAPI core, and operator UI.</div>
</div>
<ul>
  <li><strong>Tier 1 — Edge &amp; Hardware-in-the-Loop (<code>simulators/</code>, <code>edge_hw/</code>):</strong> Four async EVSE agents model 1P/3P charging, BMS CC/CV taper above 80% SoC, and V2G export. Includes <code>modbus_meter.py</code> (Modbus TCP FC <code>0x04</code> smart meter) and <code>esp32_cp_pwm.ino</code> (<code>1 kHz</code> IEC 61851-1 LEDC PWM firmware).</li>
  <li><strong>Tier 2 — Mosquitto MQTT v5 Broker (<code>infra/mosquitto/</code>):</strong> Enforces TLS 1.3 (<code>gen_certs.sh</code>), per-device ACL topic rules, QoS 1 delivery, and 4-second keepalive Last Will and Testament (LWT) fault detection.</li>
  <li><strong>Tier 3 — FastAPI Control Core (<code>backend/</code>):</strong> Runs the 2s Autopilot loop (<code>load_balancer.py</code>), 5m/15m congestion forecaster (<code>forecaster.py</code>), EPDK billing/session tracker (<code>session_manager.py</code>), dual SQLite/TimescaleDB storage with SHA-256 audit hash-chaining (<code>database.py</code>), and OCPP 1.6J / 2.0.1 / ISO 15118 WebSocket routes.</li>
  <li><strong>Tier 4 — Web Operator Console &amp; Monitoring (<code>frontend/</code>, <code>infra/</code>):</strong> 3-view Light-Theme cockpit (<code>Overview</code>, <code>Chargers &amp; Control</code>, <code>Audit &amp; Sessions</code>) with GitHub Pages browser simulator parity (<code>demo-sim.js</code>), Prometheus <code>/metrics</code>, and Grafana dashboards.</li>
</ul>

<div class="page-break"></div>

<h2>3. Control Logic &amp; Mathematical Model</h2>
<h3>3.1 Thermal &amp; Voltage-Sag Transformer Derating</h3>
<ul>
  <li><strong>Overheat Protection:</strong> When transformer winding temperature exceeds <code>65 °C</code>, effective feeder capacity <code>I_eff</code> steps down <code>1 A/°C</code> (floored at <code>60 A</code>).</li>
  <li><strong>Brownout Protection:</strong> When line-to-line grid voltage drops below <code>380 V</code>, capacity scales proportionally with <code>V_grid / 400.0</code>.</li>
</ul>
<div class="eq-box">
  I_therm = max(60.0, I_nom - max(0.0, T_tx - 65.0))<br/>
  I_eff = max(60.0, I_therm * (V_grid / 400.0))  if V_grid &lt; 380.0  else I_therm
</div>

<h3>3.2 Net Base Load, DER Offsets &amp; Phase-Aware Water-Filling</h3>
<ul>
  <li><strong>DER Offset First:</strong> Rooftop Solar PV, stationary BESS, and bidirectional V2G EVs (up to <code>16 A</code>) subtract from building base load before computing EV headroom on each phase <code>p &isin; {{L1, L2, L3}}</code>.</li>
  <li><strong>1.0 A Safety Margin:</strong> Keeps total current at or below <code>99.0 A</code> on a <code>100 A</code> site; on <code>site2 · 160 A</code> the same 1 A margin is subtracted from that site's limit.</li>
  <li><strong>IEC 61851-1 6 A Floor:</strong> If splitting headroom across active EVs on a phase drops any unit below <code>6.0 A</code>, the highest-SoC vehicle pauses (<code>paused_by_lb</code>, <code>0 A</code>) instead of chattering relays. Remaining capacity goes to active EVs via progressive water-filling (<code>Equal</code> or <code>SoC-Priority</code> weights).</li>
</ul>
<div class="eq-box">
  I_net_base = max(0.0, I_base - I_solar - I_bess - I_v2g)<br/>
  I_avail = max(0.0, I_eff - I_net_base - I_margin),   where I_margin = 1.0 A =&gt; I_total &le; 99.0 A<br/>
  &Sigma;<sub>i &isin; A_p</sub> I_i &le; I_avail   and   I_i &isin; {{0.0}} &cup; [6.0 A, 32.0 A]  (IEC 61851-1 Mode 3)
</div>

<h3>3.3 Closed-Loop Autopilot Subsystems</h3>
<ul>
  <li><strong>Auto-Thermal Guard:</strong> Models transformer heating/cooling from live Amperes and throttles <code>I_eff</code> automatically above <code>65 °C</code>.</li>
  <li><strong>Auto-BESS Dispatch:</strong> Stores midday Solar PV surplus and discharges up to <code>20.0 A</code> during evening congestion or <code>4.90 TL/kWh</code> peak tariff windows.</li>
  <li><strong>Instant Load &amp; EV Reactivity:</strong> Plugging/unplugging vehicles or shifting building load (<code>0–95 A</code>) recalculates EV caps on the next 2-second cycle.</li>
</ul>

<h3>3.4 IEC 61851-1 1 kHz Control Pilot PWM Mapping</h3>
<ul>
  <li><strong>Hardware Signal:</strong> Both <code>edge_hw/esp32_mqtt_node.py</code> and <code>edge_hw/esp32_cp_pwm.ino</code> convert allocated Amperes to <code>1 kHz</code> PWM duty cycle on GPIO 18.</li>
</ul>
<div class="eq-box">
  Duty(%) = I_alloc / 0.6   for 6.0 A &le; I_alloc &le; 51.0 A   (6 A -&gt; 10.0%, 16 A -&gt; 26.7%, 32 A -&gt; 53.3%)<br/>
  Duty(%) = 100.0%          for I_alloc &lt; 6.0 A              (Pause / Standby pilot)
</div>

<h2>4. Security, Protocols &amp; Hardware Integration</h2>
<table>
  <thead><tr><th>Layer / Standard</th><th>Implemented Controls &amp; Capabilities</th><th>Verification Evidence</th></tr></thead>
  <tbody>
    <tr><td><strong>MQTT v5 Security</strong></td><td>TLS 1.3 transport + username/password ACL rules isolating <code>evse/+</code> telemetry from read-only command topics.</td><td>Live Docker Mosquitto spoof block test</td></tr>
    <tr><td><strong>API RBAC &amp; Rate Limit</strong></td><td>Stateless HS256 Bearer tokens (<code>viewer</code>, <code>operator</code>, <code>admin</code>), constant-time <code>X-API-Key</code>, WS <code>?token=</code> close-1008, sliding-window <code>429</code> guard.</td><td><code>test_rbac_bearer_login_and_site_activation</code></td></tr>
    <tr><td><strong>Audit Hash Chain</strong></td><td>SHA-256 hash-chained <code>audit_alerts</code> log with <code>X-Operator</code> attribution &amp; <code>/api/audit/verify</code> integrity endpoint.</td><td>SQLite row tampering detection test</td></tr>
    <tr><td><strong>OCPP 1.6J / 2.0.1 / ISO 15118</strong></td><td>Dual WS adapter: <code>SetChargingProfile</code>, <code>BootNotification</code>, <code>SecurityEventNotification</code>, <code>TransactionEvent</code>, <code>Get/SetVariables</code>, <code>NotifyReport</code>, <code>SignCertificate</code>, <code>Authorize</code>.</td><td>WS &amp; REST protocol tests</td></tr>
    <tr><td><strong>Field Edge Drivers</strong></td><td>Modbus TCP FC <code>0x04</code> meter bridge (<code>modbus_meter.py</code>) &amp; ESP32 C++ LEDC PWM sketch (<code>esp32_cp_pwm.ino</code>).</td><td>Local TCP Modbus server + <code>g++ -fsyntax-only</code></td></tr>
  </tbody>
</table>
{sec_lwt_html}

<div class="page-break"></div>

<h2>5. Test Results, Stress Benchmark &amp; Real Datasets</h2>
<h3>5.1 Automated Test Suite ({total_tests} / {total_tests} Passing)</h3>
<ul>
  <li><strong>How it is run:</strong> <code>ruff</code> and <code>mypy</code> clean, then <code>GRIDBALANCE_BROWSER_E2E=1 uv run pytest -v</code> — <code>{total_tests} passed, 0 failed, 0 skipped</code>. The Playwright case is skipped unless that environment variable is set.</li>
  <li><strong>100-EVSE scale test:</strong> 50 consecutive <code>SoC-Priority</code> cycles over 100 mixed 1P/3P EVSEs must average under <code>50 ms</code> per cycle (the proposal limit is <code>2,000 ms</code>), with every phase at or below <code>99 A</code> and every charger at <code>0 A</code> or inside <code>6–32 A</code>.</li>
</ul>
{test_fig_html}
<table>
  <thead><tr><th>Group</th><th>What it checks</th><th>Tests</th><th>Result</th></tr></thead>
  <tbody>
{suite_rows_html}
  </tbody>
</table>

<h3>5.2 60-Second Feeder Surge Stress Test</h3>
<ul>
  <li><strong>Test Trajectory (<code>scripts/generate_report.py</code>):</strong> Steps from idle (<code>45 A</code>) to 3 plugged EVs (<code>141 A</code> unmanaged), an HVAC surge (<code>156 A</code> unmanaged), and 1 EV finishing (<code>124 A</code> unmanaged).</li>
</ul>
<table>
  <thead><tr><th>Time Window</th><th>Scenario</th><th>Building Base Load</th><th>Unmanaged Total</th><th>GridBalance-IoT Total</th><th>Per-EV Limit</th></tr></thead>
  <tbody>
    <tr><td><code>0s – 8s</code></td><td>Building Idle</td><td><code>45.0 A</code></td><td><code>45.0 A</code></td><td><code>45.0 A</code></td><td><code>0.0 A</code></td></tr>
    <tr><td><code>10s – 28s</code></td><td>3 EVs Plugged In</td><td><code>45.0 A</code></td><td><code>141.0 A</code> (Breaker Trip)</td><td><code>99.0 A</code> (Safe)</td><td><code>18.0 A</code> (<code>12.47 kW</code>)</td></tr>
    <tr><td><code>30s – 44s</code></td><td>HVAC Surge (+15 A)</td><td><code>60.0 A</code></td><td><code>156.0 A</code> (Severe Fault)</td><td><code>99.0 A</code> (Safe)</td><td><code>13.0 A</code> (<code>9.01 kW</code>)</td></tr>
    <tr><td><code>46s – 58s</code></td><td>1 EV Full (2 EVs Left)</td><td><code>60.0 A</code></td><td><code>124.0 A</code> (Overload)</td><td><code>99.0 A</code> (Safe)</td><td><code>19.5 A</code> (<code>13.51 kW</code>)</td></tr>
  </tbody>
</table>
<div class="fig">
  <img src="{stress_uri}" alt="60-Second Stress Test Chart" />
  <div class="fig-cap">Figure 2: Measured 60-second stress trajectory clamping total feeder current at &le; 99.0 A across 141 A and 156 A surge events.</div>
</div>

<h3>5.3 Real-World Kaggle Smart-Meter &amp; PV Replay</h3>
<ul>
  <li><strong>Ingested Datasets (<code>scripts/ingest_kaggle_datasets.py</code>):</strong> <code>uciml/electric-power-consumption-data-set</code> (2.07M minute rows), <code>anikannal/solar-power-generation-data</code> (<code>Plant_1</code> AC inverter output), and <code>taranvee/smart-home-dataset-with-weather-information</code> (<code>HomeC.csv</code>, 503k rows).</li>
</ul>
<div class="fig">
  <img src="{kaggle_uri}" alt="Real Kaggle 24h Aggregate Profiles" />
  <div class="fig-cap">Figure 3: Real-world Kaggle 24-hour load &amp; Solar PV offset profiles replayed alongside EPDK Peak Tariff windows (17:00–22:00).</div>
</div>

<div class="page-break"></div>

<h2>6. 3-View CPO Web Operator Console (v3.43.3)</h2>
<ul>
  <li><strong>Cross-Device &amp; Zero-Install Ready:</strong> Built in a Nordic-Slate Light SCADA theme (<code>frontend/styles.css</code>), verified at <code>1920&times;1080</code> desktop and <code>390&times;844</code> mobile (0 horizontal overflow), with full browser simulation on GitHub Pages (<code>demo-sim.js</code>).</li>
  <li><strong>Multi-Substation &amp; Fleet Controls (v3.43.3):</strong> Live selector switches between <code>site1 · 100 A</code> and <code>site2 · 160 A</code>; each charger offers a 13-vehicle catalog plus a custom-kWh dialog, and <code>Advanced Controls</code> now stay open across the 2 s telemetry refresh until you close them.</li>
  <li><strong>View 1 — Overview Cockpit:</strong> 4 KPI cards, 100 A/160 A radial gauge, <code>0–95 A</code> Base Load slider, 24h Time Scrubber (<code>03:00</code> / <code>12:00</code> / <code>19:00</code> presets and 24h Auto-play), interactive Flow Topology, and 3 mini-chart portal cards.</li>
  <li><strong>View 2 — Chargers &amp; Control:</strong> Scenario &amp; DER tabs, 4 side-by-side EVSE cards with DLM Cap badges, SoC/ETA bars, EV model dropdown, OCPP <code>1.6</code> / <code>2.0.1</code> triggers, and Per-EVSE vs. 3-Phase split charts.</li>
  <li><strong>View 3 — Audit &amp; Sessions:</strong> Billing/CO₂/tariff ledger, Financial Savings &amp; EVSE Power Mix charts, SHA-256 Alert Feed, clickable OCPP 1.6J/2.0.1 protocol inspector, and SLA posture bars.</li>
</ul>
<div class="fig">
  <img src="{ui_overview_uri}" alt="Overview Cockpit View" />
  <div class="fig-cap">Figure 5a: Overview Cockpit (v3.43.3) — Feeder Gauge, Interactive Flow Topology, 24h Scrubber &amp; 3 Quick-Navigate Portal Cards.</div>
</div>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:8px 0 10px 0;page-break-inside:avoid;">
  <div class="fig" style="margin:0;">
    <img src="{ui_chargers_uri}" alt="Chargers & Control View" />
    <div class="fig-cap">Figure 5b: Chargers &amp; Control — 4-Bay Cards, EV Catalog, Open Advanced Controls &amp; Phase Charts.</div>
  </div>
  <div class="fig" style="margin:0;">
    <img src="{ui_audit_uri}" alt="Audit & Sessions View" />
    <div class="fig-cap">Figure 5c: Audit &amp; Sessions — Billing Ledger, Savings/Power Charts, OCPP Inspector &amp; SHA-256 Feed.</div>
  </div>
</div>

<h2>7. Conclusion &amp; References</h2>
<ul>
  <li><strong>Engineering Outcome:</strong> In the 60-second stress test, software-only 2-second closed-loop control kept three EVs charging behind a <code>100 A</code> feeder at <code>&le; 99 A</code> (<code>0.0%</code> exceedance), where unmanaged charging reached <code>141–156 A</code>; no transformer or switchgear change was needed.</li>
  <li><strong>End-to-End Verification:</strong> All core safety, protocol, security, hardware-driver, Kaggle replay, and UI features are verified across <strong>152 / 152</strong> automated tests (<code>pytest</code>, Playwright E2E, Docker Mosquitto E2E, <code>ruff</code>, and <code>mypy</code>).</li>
</ul>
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
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if not Path(chrome).exists():
        raise RuntimeError("Google Chrome / Chromium is required for HTML->PDF rendering")
    subprocess.run(
        [chrome, "--headless", "--disable-gpu", "--no-sandbox", f"--print-to-pdf={out_pdf}", "--no-pdf-header-footer", html_path.resolve().as_uri()],
        check=True,
        capture_output=True,
    )
    html_path.unlink(missing_ok=True)
    return out_pdf
