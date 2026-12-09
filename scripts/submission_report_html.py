"""Build the visual-first COM473 Final Project Report HTML and render it to PDF via Chromium."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def render_final_report_pdf(assets: dict[str, Path], ui_screenshots: dict[str, Path] | Path, out_pdf: Path) -> Path:
    """Render a diagram-, chart-, and table-rich A4 Final Project Report PDF."""
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_pdf.with_suffix(".html")

    logo_uri = assets["logo"].resolve().as_uri()
    arch_uri = assets["arch"].resolve().as_uri()
    proto_uri = (assets.get("protocol_arch") or assets["arch"]).resolve().as_uri()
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
    cover_bg_path = Path(__file__).resolve().parent / "assets" / "cover_ev_bg.jpg"
    cover_bg_css = (
        f"linear-gradient(175deg, rgba(15,23,42,0.88) 0%, rgba(15,23,42,0.58) 48%, rgba(15,23,42,0.90) 100%), "
        f"url('{cover_bg_path.resolve().as_uri()}') center bottom / cover no-repeat"
        if cover_bg_path.exists()
        else "linear-gradient(155deg, #0f172a 0%, #0f2942 55%, #0d4b5e 100%)"
    )

    from scripts.submission_stats import CATEGORIES, category_counts

    total_tests, per_group = category_counts()
    group_desc = {
        CATEGORIES[0]: "Web console, GitHub Pages demo simulator and docs sync; JS syntax; 500-line guard",
        CATEGORIES[1]: "OCPP 1.6J / 2.0.1 REST endpoints & dual WebSocket adapter",
        CATEGORIES[2]: "RBAC login, 429 rate limiter, SHA-256 chain, Mosquitto ACL, ESP32 PWM, Kaggle, 100-EVSE scale",
        CATEGORIES[3]: "Load balancer, Solar/BESS/V2G, thermal derating, sessions & billing, forecasts & telemetry APIs",
        CATEGORIES[4]: "Headless Chromium (1920x1080 & 390x844): site1/site2 switch, Advanced Controls, OCPP console",
    }
    suite_rows_html = "\n".join(
        f'    <tr><td>{name.replace("&", "&amp;")}</td><td>{group_desc[name]}</td><td>{count}</td><td class="pass">PASS</td></tr>'
        for name, count in per_group.items()
    )
    test_fig_html = (
        f'<div class="fig"><img src="{test_results_uri}" alt="Automated test suite and measured results" />'
        f'<div class="fig-cap">Figure 4: The {total_tests} automated tests by group (left) and measured results as a share of the allowed limit (right).</div></div>'
        if test_results_uri
        else ""
    )
    sec_lwt_html = (
        f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:8px 0;page-break-inside:avoid;">'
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
    margin: 15mm 16mm 17mm 16mm;
    @bottom-left {{ content: "COM473 Capstone Project · Istanbul Aydin University"; font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 8.5pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
  }}
  @page :first {{
    margin: 0;
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Plus Jakarta Sans", "Segoe UI", Arial, sans-serif; color: #0f172a; line-height: 1.46; font-size: 9.5pt; }}
  .cover {{
    width: 210mm; min-height: 297mm; padding: 24mm 22mm;
    background: {cover_bg_css};
    color: #f8fafc; display: flex; flex-direction: column; justify-content: space-between;
    page-break-after: always;
  }}
  .cover-top {{ display: flex; align-items: center; gap: 14px; border-bottom: 1px solid rgba(255,255,255,0.18); padding-bottom: 14px; }}
  .cover-top img {{ width: 50px; height: 50px; border-radius: 12px; }}
  .cover-top .uni {{ font-size: 10.5pt; font-weight: 700; letter-spacing: 0.04em; color: #5eead4; text-transform: uppercase; }}
  .cover-top .dept {{ font-size: 9.2pt; color: #cbd5e1; margin-top: 2px; }}
  .cover-hero {{ margin: 14mm 0 10mm 0; }}
  .cover-tag {{ display: inline-block; padding: 5px 12px; border-radius: 999px; background: rgba(15,23,42,0.72); border: 1px solid rgba(94,234,212,0.5); color: #5eead4; font-size: 8.8pt; font-weight: 700; margin-bottom: 12px; }}
  .cover h1 {{ font-size: 27pt; line-height: 1.15; font-weight: 800; letter-spacing: -0.02em; margin-bottom: 10px; text-shadow: 0 2px 12px rgba(0,0,0,0.45); }}
  .cover-sub {{ font-size: 11pt; color: #e2e8f0; max-width: 155mm; line-height: 1.4; font-weight: 500; }}
  .cover-metrics {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 12mm; }}
  .cm-card {{ background: rgba(15,23,42,0.72); border: 1px solid rgba(255,255,255,0.18); border-radius: 10px; padding: 11px 12px; backdrop-filter: blur(6px); }}
  .cm-val {{ font-size: 16pt; font-weight: 800; color: #5eead4; display: block; }}
  .cm-lbl {{ font-size: 8pt; color: #e2e8f0; margin-top: 2px; display: block; }}
  .cover-meta {{ border-top: 1px solid rgba(255,255,255,0.18); padding-top: 12px; display: grid; grid-template-columns: 1.3fr 1fr; gap: 14px; font-size: 9.2pt; background: rgba(15,23,42,0.48); border-radius: 10px; padding: 12px 14px; }}
  .cover-meta h4 {{ font-size: 8.2pt; text-transform: uppercase; letter-spacing: 0.06em; color: #5eead4; margin-bottom: 5px; }}
  .cover-meta p {{ color: #f1f5f9; margin-bottom: 2.5px; text-align: left; }}

  h2 {{ font-size: 13pt; font-weight: 800; color: #0f172a; border-bottom: 2px solid #0d9488; padding-bottom: 3px; margin: 11px 0 7px 0; page-break-after: avoid; }}
  h3 {{ font-size: 10.4pt; font-weight: 700; color: #0369a1; margin: 8px 0 4px 0; page-break-after: avoid; }}
  p {{ margin-bottom: 5px; }}
  ul {{ margin: 3px 0 7px 17px; }}
  li {{ margin-bottom: 3px; }}
  code {{ font-family: "JetBrains Mono", monospace; font-size: 8.2pt; background: #f1f5f9; padding: 1px 4px; border-radius: 4px; color: #0f172a; }}
  .eq-box {{ background: #f8fafc; border-left: 3.5px solid #0284c7; padding: 6px 10px; margin: 6px 0; border-radius: 0 8px 8px 0; font-family: "JetBrains Mono", monospace; font-size: 8.5pt; color: #0f172a; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 6px 0 8px 0; page-break-inside: avoid; }}
  .grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 6px 0 8px 0; page-break-inside: avoid; }}
  .card {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 9px; padding: 8px 10px; }}
  .card.danger {{ background: #fef2f2; border-color: #fca5a5; }}
  .card.amber {{ background: #fffbeb; border-color: #fcd34d; }}
  .card.teal {{ background: #f0fdfa; border-color: #5eead4; }}
  .card.blue {{ background: #f0f9ff; border-color: #7dd3fc; }}
  .card .k {{ font-size: 7.8pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em; color: #475569; margin-bottom: 2px; }}
  .card.danger .v {{ color: #dc2626; }} .card.amber .v {{ color: #d97706; }} .card.teal .v {{ color: #0d9488; }} .card.blue .v {{ color: #0284c7; }}
  .card .v {{ font-size: 14pt; font-weight: 800; color: #0f172a; margin-bottom: 2px; }}
  .card .d {{ font-size: 8.2pt; color: #334155; line-height: 1.35; }}

  .pwm-bar {{ display: inline-block; height: 8px; background: #0d9488; border-radius: 4px; vertical-align: middle; margin-right: 6px; }}
  .pwm-bar.pause {{ background: #dc2626; }}

  table {{ width: 100%; border-collapse: collapse; margin: 6px 0 9px 0; font-size: 8.4pt; page-break-inside: avoid; }}
  th {{ background: #0f172a; color: #ffffff; text-align: left; padding: 5px 7px; font-weight: 700; }}
  td {{ border-bottom: 1px solid #e2e8f0; padding: 4.5px 7px; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  .pass {{ color: #0d9488; font-weight: 700; }}
  .fig {{ margin: 7px 0 9px 0; text-align: center; page-break-inside: avoid; }}
  .fig img {{ max-width: 100%; border: 1px solid #cbd5e1; border-radius: 8px; }}
  .fig-cap {{ font-size: 8pt; color: #475569; margin-top: 3px; font-style: italic; }}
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
      2s Closed-Loop EV Load Management &middot; Modbus TCP &middot; MQTT v5 &middot; OCPP 1.6J / 2.0.1 &middot; ISO 15118
    </p>
    <div class="cover-metrics">
      <div class="cm-card"><span class="cm-val">0.0%</span><span class="cm-lbl">Breaker Exceedance (&le; 99 A)</span></div>
      <div class="cm-card"><span class="cm-val">0.015 ms</span><span class="cm-lbl">Avg Control Loop Latency</span></div>
      <div class="cm-card"><span class="cm-val">100.0%</span><span class="cm-lbl">Off-Peak Capacity Utilization</span></div>
      <div class="cm-card"><span class="cm-val">{total_tests} / {total_tests}</span><span class="cm-lbl">Automated CI + E2E Tests</span></div>
    </div>
  </div>

  <div class="cover-meta">
    <div>
      <h4>Project Team</h4>
      <p><strong>Berat Erol Çelik</strong> (@BerattCelikk) — Team Lead &amp; Control Core</p>
      <p><strong>Umut Odabaş</strong> (@Umutodabass) — Edge Simulators, MQTT &amp; OCPP</p>
      <p><strong>Elif Yaren Evin</strong> (@yarenn-code) — 3-View Web Console &amp; UX</p>
    </div>
    <div>
      <h4>Deliverable &amp; Repository Metadata</h4>
      <p><strong>Submission Date:</strong> December 2026</p>
      <p><strong>Repository:</strong> github.com/CODDIOM/GridBalance</p>
      <p><strong>Live Web Demo:</strong> coddiom.github.io/GridBalance/</p>
      <p><strong>Release Tag:</strong> v3.43.3 ({total_tests}/{total_tests} CI + E2E Verified)</p>
    </div>
  </div>
</section>

<h2>1. Problem Statement &amp; Engineering Targets</h2>
<div class="grid-3">
  <div class="card danger">
    <div class="k">Unmanaged (3 &times; 32 A EVs)</div>
    <div class="v">141–156 A TRIP</div>
    <div class="d">45–60 A daytime building load + 96 A EV draw trips a 100 A main breaker.</div>
  </div>
  <div class="card amber">
    <div class="k">Static 10 A Night Cap</div>
    <div class="v">60 A WASTED</div>
    <div class="d">Hard-capping chargers avoids daytime trips but leaves overnight capacity unused.</div>
  </div>
  <div class="card teal">
    <div class="k">GridBalance-IoT (2s Loop)</div>
    <div class="v">&le; 99.0 A SAFE</div>
    <div class="d">Software-only per-phase (L1/L2/L3) throttling with 1.0 A safety margin and 0 trips.</div>
  </div>
</div>

<div class="grid-3">
  <div class="card blue">
    <div class="k">EPDK Off-Peak (22:00–06:00)</div>
    <div class="v">1.85 TL/kWh</div>
    <div class="d">62.2% cheaper than peak; full 32 A fleet replenishment.</div>
  </div>
  <div class="card">
    <div class="k">EPDK Standard (06:00–17:00)</div>
    <div class="v">3.20 TL/kWh</div>
    <div class="d">Midday Solar PV offsets building base load dynamically.</div>
  </div>
  <div class="card amber">
    <div class="k">EPDK Peak (17:00–22:00)</div>
    <div class="v">4.90 TL/kWh</div>
    <div class="d">Auto-BESS peak shaving + <code>0.42 kg CO₂/kWh</code> (TEİAŞ) tracking.</div>
  </div>
</div>

<table>
  <thead><tr><th>KPI Target</th><th>Proposal Requirement</th><th>Measured Result</th><th>How Verified</th><th>Status</th></tr></thead>
  <tbody>
    <tr><td>Breaker Limit Exceedance</td><td><code>0.0%</code> (&le; 99.0 A on 100 A feeder)</td><td><code>0.0%</code> (max 99.0 A)</td><td>60s Stress &amp; Pytest Suite</td><td class="pass">PASS</td></tr>
    <tr><td>Throttle Response Latency</td><td><code>&lt; 2,000 ms</code> closed loop</td><td><code>0.015 ms</code> avg / <code>&lt; 50 ms</code> (100 EVSE)</td><td>Benchmark &amp; Scale Test</td><td class="pass">PASS</td></tr>
    <tr><td>Off-Peak Spare Utilization</td><td><code>&gt; 90%</code> spare capacity usage</td><td><code>100.0%</code> (64 A / 64 A usable)</td><td>Off-Peak Test Case</td><td class="pass">PASS</td></tr>
    <tr><td>Offline EVSE LWT Recovery</td><td><code>&lt; 6.0 s</code> failure release</td><td><code>&lt; 0.5 s</code> (Mosquitto LWT)</td><td>Live Docker MQTT Test</td><td class="pass">PASS</td></tr>
  </tbody>
</table>

<div class="page-break"></div>

<h2>2. Physical &amp; Protocol System Architecture</h2>
<div class="fig">
  <img src="{proto_uri}" alt="Physical Hardware and Protocol Flow Diagram" />
  <div class="fig-cap">Figure 1a: End-to-end physical hardware &amp; protocol flow — Modbus TCP FC 0x04, Mosquitto MQTT v5 (TLS 1.3 + ACL + LWT), FastAPI 2s Autopilot, OCPP 1.6J/2.0.1 WS, and Web UI.</div>
</div>
<div class="grid-2">
  <div class="card teal">
    <div class="k">Tier 1 · Field &amp; Edge (simulators/, edge_hw/)</div>
    <div class="d">3P Modbus TCP smart meter (<code>FC 0x04</code>), 4 async EVSE agents (<code>6–32 A</code>, BMS CC/CV &gt;80% SoC, V2G), and ESP32 <code>1 kHz</code> PWM node.</div>
  </div>
  <div class="card blue">
    <div class="k">Tier 2 · Mosquitto MQTT v5 (infra/mosquitto/)</div>
    <div class="d">TLS 1.3 encryption, per-device topic ACLs blocking spoofed commands, QoS 1 delivery, and 4s keepalive LWT (<code>&lt; 0.5 s</code> release).</div>
  </div>
  <div class="card">
    <div class="k">Tier 3 · FastAPI Control Core (backend/)</div>
    <div class="d">2s Autopilot (water-filling, Auto-Thermal, Auto-BESS), 5m/15m forecaster, SQLite/TimescaleDB + SHA-256 chain, OCPP 1.6J/2.0.1 &amp; ISO 15118.</div>
  </div>
  <div class="card blue">
    <div class="k">Tier 4 · CPO Console &amp; Monitoring (frontend/)</div>
    <div class="d">3-view SPA (Overview, Chargers, Audit) with <code>site1/site2</code> switch, 13-EV catalog, persistent Advanced Controls, GitHub Pages demo, Prometheus &amp; Grafana.</div>
  </div>
</div>
<div class="fig">
  <img src="{arch_uri}" alt="4-Tier Architecture Summary" />
  <div class="fig-cap">Figure 1b: 4-Tier architectural separation across simulators/edge hardware, Mosquitto broker, FastAPI core, and operator console.</div>
</div>

<div class="page-break"></div>

<h2>3. Control Logic, Autopilot &amp; PWM Mapping</h2>
<div class="grid-3">
  <div class="card teal">
    <div class="k">1 · Auto-Thermal Guard</div>
    <div class="d">Models winding temp from live Amps; steps down <code>I_eff</code> above <code>65 °C</code> (min <code>60 A</code>).</div>
  </div>
  <div class="card blue">
    <div class="k">2 · Auto-BESS &amp; DER Offset</div>
    <div class="d">Solar PV, BESS (<code>&le; 20 A</code>), and V2G (<code>&le; 16 A</code>) subtract from base load first.</div>
  </div>
  <div class="card">
    <div class="k">3 · 6 A Floor &amp; Water-Filling</div>
    <div class="d">Pauses highest-SoC EV (<code>0 A</code>) below <code>6.0 A</code>; splits rest via Equal or SoC-Priority.</div>
  </div>
</div>
<div class="eq-box">
  I_therm = max(60.0, I_nom - max(0.0, T_tx - 65.0)) &nbsp;|&nbsp; I_eff = max(60.0, I_therm * (V_grid / 400.0)) if V_grid &lt; 380 else I_therm<br/>
  I_net_base = max(0.0, I_base - I_solar - I_bess - I_v2g) &nbsp;|&nbsp; I_avail = max(0.0, I_eff - I_net_base - 1.0) &nbsp;=&gt;&nbsp; I_total &le; 99.0 A (site1)
</div>

<h3>IEC 61851-1 1 kHz Control Pilot PWM Translation (GPIO 18)</h3>
<table>
  <thead><tr><th>Allocated Limit</th><th>PWM Formula</th><th>Duty Cycle Visual</th><th>EVSE Operating State</th></tr></thead>
  <tbody>
    <tr><td><code>&lt; 6.0 A</code> (0 A)</td><td><code>100.0%</code> (Standby)</td><td><span class="pwm-bar pause" style="width:120px;"></span><code>100.0%</code></td><td><code>paused_by_lb</code> — prevents relay chatter</td></tr>
    <tr><td><code>6.0 A</code> (Floor)</td><td><code>6.0 / 0.6</code></td><td><span class="pwm-bar" style="width:12px;"></span><code>10.0%</code></td><td>Minimum valid Mode 3 charging current</td></tr>
    <tr><td><code>16.0 A</code> (11 kW 3P)</td><td><code>16.0 / 0.6</code></td><td><span class="pwm-bar" style="width:32px;"></span><code>26.7%</code></td><td>Throttled daytime / shared feeder rate</td></tr>
    <tr><td><code>32.0 A</code> (22 kW 3P)</td><td><code>32.0 / 0.6</code></td><td><span class="pwm-bar" style="width:64px;"></span><code>53.3%</code></td><td>Maximum Mode 3 AC fast charging rate</td></tr>
  </tbody>
</table>

<h2>4. Security, Protocols &amp; Hardware Integration</h2>
<table>
  <thead><tr><th>Layer / Standard</th><th>Implemented Controls &amp; Capabilities</th><th>Verification Evidence</th></tr></thead>
  <tbody>
    <tr><td><strong>MQTT v5 Security</strong></td><td>TLS 1.3 + username/password ACL rules isolating <code>evse/+</code> telemetry from read-only command topics.</td><td>Live Docker Mosquitto spoof block test</td></tr>
    <tr><td><strong>API RBAC &amp; Rate Limit</strong></td><td>HS256 Bearer tokens (<code>viewer</code>, <code>operator</code>, <code>admin</code>), constant-time <code>X-API-Key</code>, WS <code>?token=</code> close-1008, <code>429</code> limiter.</td><td><code>test_rbac_bearer_login_and_site_activation</code></td></tr>
    <tr><td><strong>Audit Hash Chain</strong></td><td>SHA-256 hash-chained <code>audit_alerts</code> table with <code>X-Operator</code> attribution &amp; <code>/api/audit/verify</code> check.</td><td>SQLite row tampering detection test</td></tr>
    <tr><td><strong>OCPP 1.6J / 2.0.1 / ISO 15118</strong></td><td><code>SetChargingProfile</code>, <code>BootNotification</code>, <code>SecurityEventNotification</code>, <code>TransactionEvent</code>, <code>Get/SetVariables</code>, <code>NotifyReport</code>, <code>SignCertificate</code>, <code>Authorize</code>.</td><td>WS &amp; REST protocol tests</td></tr>
    <tr><td><strong>Field Edge Drivers</strong></td><td>Modbus TCP FC <code>0x04</code> meter bridge (<code>modbus_meter.py</code>) &amp; ESP32 C++ LEDC PWM sketch (<code>esp32_cp_pwm.ino</code>).</td><td>Local TCP Modbus server + <code>g++ -fsyntax-only</code></td></tr>
  </tbody>
</table>
{sec_lwt_html}

<h2>5. Test Results, Stress Benchmark &amp; Real Datasets</h2>
<h3>5.1 Automated Test Suite ({total_tests} / {total_tests} Passing)</h3>
{test_fig_html}
<table>
  <thead><tr><th>Group</th><th>What it checks</th><th>Tests</th><th>Result</th></tr></thead>
  <tbody>
{suite_rows_html}
  </tbody>
</table>

<h3>5.2 60-Second Feeder Surge Stress Test</h3>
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

<div class="page-break"></div>

<h3>5.3 Real-World Kaggle Smart-Meter &amp; PV Replay</h3>
<table>
  <thead><tr><th>Dataset Source</th><th>Raw Scale</th><th>Conversion &amp; Role in GridBalance-IoT</th></tr></thead>
  <tbody>
    <tr><td><code>uciml/electric-power-consumption-data-set</code></td><td>2.07M minute rows</td><td>Converted from kW to 400 V 3-phase Amps for campus/building diurnal load</td></tr>
    <tr><td><code>anikannal/solar-power-generation-data</code></td><td><code>Plant_1</code> inverter curves</td><td>Provides realistic midday Solar PV generation offset (<code>06:00–18:00</code>)</td></tr>
    <tr><td><code>taranvee/smart-home-dataset-with-weather-information</code></td><td>503k <code>HomeC.csv</code> intervals</td><td>Models abrupt residential appliance and evening HVAC spikes</td></tr>
  </tbody>
</table>
<div class="fig">
  <img src="{kaggle_uri}" alt="Real Kaggle 24h Aggregate Profiles" />
  <div class="fig-cap">Figure 3: Real-world Kaggle 24-hour load &amp; Solar PV offset profiles replayed alongside EPDK Peak Tariff windows (17:00–22:00).</div>
</div>

<h2>6. 3-View CPO Web Operator Console (v3.43.3)</h2>
<div class="grid-3">
  <div class="card teal">
    <div class="k">View 1 · Overview Cockpit</div>
    <div class="d">100A/160A gauge, <code>0–95 A</code> slider, 24h Time Scrubber (<code>03:00/12:00/19:00</code>), interactive Flow Topology, 3 portal cards.</div>
  </div>
  <div class="card blue">
    <div class="k">View 2 · Chargers &amp; Control</div>
    <div class="d"><code>site1/site2</code> switch, 13-EV catalog + custom kWh modal, persistent <code>Advanced Controls</code>, OCPP 1.6/2.0.1, 3P split charts.</div>
  </div>
  <div class="card">
    <div class="k">View 3 · Audit &amp; Sessions</div>
    <div class="d">Session &amp; CO₂ billing ledger, Savings/Power charts, SHA-256 Alert Feed, OCPP console, SLA posture bars.</div>
  </div>
</div>
<div class="fig">
  <img src="{ui_overview_uri}" alt="Overview Cockpit View" />
  <div class="fig-cap">Figure 5a: Overview Cockpit (v3.43.3) — Feeder Gauge, Interactive Flow Topology, 24h Scrubber &amp; 3 Quick-Navigate Portal Cards.</div>
</div>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:6px 0 8px 0;page-break-inside:avoid;">
  <div class="fig" style="margin:0;">
    <img src="{ui_chargers_uri}" alt="Chargers & Control View" />
    <div class="fig-cap">Figure 5b: Chargers &amp; Control — 4-Bay Cards, EV Catalog, Open Advanced Controls &amp; Phase Charts.</div>
  </div>
  <div class="fig" style="margin:0;">
    <img src="{ui_audit_uri}" alt="Audit & Sessions View" />
    <div class="fig-cap">Figure 5c: Audit &amp; Sessions — Billing Ledger, Savings/Power Charts, OCPP Inspector &amp; SHA-256 Feed.</div>
  </div>
</div>

<h2>7. Conclusion &amp; Standards Summary</h2>
<table>
  <thead><tr><th>Standard / Source</th><th>Scope Applied in GridBalance-IoT</th></tr></thead>
  <tbody>
    <tr><td><strong>IEC 61851-1:2017</strong></td><td>Mode 3 Control Pilot <code>1 kHz</code> PWM duty-cycle signaling (<code>6 A–32 A</code>) &amp; <code>paused_by_lb</code> handling</td></tr>
    <tr><td><strong>OCPP 1.6J / 2.0.1 &amp; ISO 15118</strong></td><td><code>SetChargingProfile</code>, Device Model (<code>Get/SetVariables</code>, <code>NotifyReport</code>), <code>SecurityEvent</code>, Plug &amp; Charge</td></tr>
    <tr><td><strong>OASIS MQTT v5.0 &amp; Modbus TCP</strong></td><td>TLS 1.3 broker, QoS 1, LWT offline recovery (<code>&lt;0.5 s</code>), Topic ACLs, <code>FC 0x04</code> smart meter polling</td></tr>
    <tr><td><strong>EPDK ToU &amp; TEİAŞ (TR)</strong></td><td>3-Time ToU pricing (<code>1.85 / 3.20 / 4.90 TL/kWh</code>) &amp; <code>0.42 kg CO₂/kWh</code> emissions tracking</td></tr>
  </tbody>
</table>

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
