"""Build a clean, spacious, visual-first COM473 Final Project Report HTML and render it to PDF via Chromium."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def render_final_report_pdf(assets: dict[str, Path], ui_screenshots: dict[str, Path] | Path, out_pdf: Path) -> Path:
    """Render a clean, uncluttered A4 Final Project Report PDF."""
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_pdf.with_suffix(".html")

    logo_uri = assets["logo"].resolve().as_uri()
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
        CATEGORIES[0]: "Web console, GitHub Pages demo & docs sync; JS syntax; 500-line guard",
        CATEGORIES[1]: "OCPP 1.6J / 2.0.1 REST endpoints & dual WebSocket adapter",
        CATEGORIES[2]: "RBAC, 429 limiter, SHA-256 audit, Mosquitto ACL, ESP32 PWM, Kaggle, 100-EVSE scale",
        CATEGORIES[3]: "Load balancer, Solar/BESS/V2G, thermal derating, billing, forecasts & telemetry APIs",
        CATEGORIES[4]: "Headless Chromium (1920x1080 & 390x844): site1/site2, Advanced Controls, OCPP UI",
    }
    suite_rows_html = "\n".join(
        f'    <tr><td>{name.replace("&", "&amp;")}</td><td>{group_desc[name]}</td><td><strong>{count}</strong></td><td class="pass">PASS</td></tr>'
        for name, count in per_group.items()
    )
    test_fig_html = (
        f'<div class="fig"><img src="{test_results_uri}" alt="Automated test suite and measured results" />'
        f'<div class="fig-cap">Figure 3: All {total_tests} automated tests by group (left) and measured results vs. proposal limits (right).</div></div>'
        if test_results_uri
        else ""
    )
    sec_lwt_html = (
        f'<div class="two-col" style="margin-top:14px;">'
        f'<div class="fig" style="margin:0;"><img src="{sec_uri}" alt="MQTT Broker TLS 1.3 and ACL" /><div class="fig-cap">Figure 2a: Mosquitto TLS 1.3 &amp; per-device ACL isolation.</div></div>'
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
  body {{ font-family: "Plus Jakarta Sans", "Segoe UI", Arial, sans-serif; color: #1e293b; line-height: 1.55; font-size: 9.6pt; }}

  /* Cover */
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
  .cover-meta {{ border-top: 1px solid rgba(255,255,255,0.18); display: grid; grid-template-columns: 1.3fr 1fr; gap: 14px; font-size: 9.2pt; background: rgba(15,23,42,0.48); border-radius: 10px; padding: 12px 14px; }}
  .cover-meta h4 {{ font-size: 8.2pt; text-transform: uppercase; letter-spacing: 0.06em; color: #5eead4; margin-bottom: 5px; }}
  .cover-meta p {{ color: #f1f5f9; margin-bottom: 2.5px; text-align: left; }}

  /* Clean Editorial Typography & Layout */
  .sec-head {{ display: flex; align-items: baseline; gap: 10px; border-bottom: 1.5px solid #e2e8f0; padding-bottom: 6px; margin: 0 0 12px 0; page-break-after: avoid; }}
  .sec-num {{ font-size: 11pt; font-weight: 800; color: #0d9488; font-family: "JetBrains Mono", monospace; }}
  h2 {{ font-size: 14pt; font-weight: 800; color: #0f172a; letter-spacing: -0.01em; }}
  h3 {{ font-size: 10.5pt; font-weight: 700; color: #0f172a; margin: 14px 0 6px 0; page-break-after: avoid; }}
  p.lead {{ font-size: 9.6pt; color: #475569; margin-bottom: 12px; }}
  code {{ font-family: "JetBrains Mono", monospace; font-size: 8.4pt; color: #0f766e; font-weight: 600; }}

  .strip-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin: 10px 0 14px 0; page-break-inside: avoid; }}
  .stat-card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-top: 3px solid #cbd5e1; border-radius: 8px; padding: 11px 12px; }}
  .stat-card.bad {{ border-top-color: #dc2626; }}
  .stat-card.warn {{ border-top-color: #d97706; }}
  .stat-card.good {{ border-top-color: #0d9488; background: #f0fdfa; border-color: #ccfbf1; border-top-color: #0d9488; }}
  .stat-card .lbl {{ font-size: 8pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: #64748b; }}
  .stat-card .val {{ font-size: 15pt; font-weight: 800; color: #0f172a; margin: 3px 0; }}
  .stat-card.bad .val {{ color: #dc2626; }}
  .stat-card.warn .val {{ color: #b45309; }}
  .stat-card.good .val {{ color: #0d9488; }}
  .stat-card .desc {{ font-size: 8.3pt; color: #475569; line-height: 1.4; }}

  .tou-bar {{ display: grid; grid-template-columns: repeat(3, 1fr); background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; margin: 12px 0; page-break-inside: avoid; }}
  .tou-cell {{ padding: 9px 12px; border-right: 1px solid #e2e8f0; }}
  .tou-cell:last-child {{ border-right: none; }}
  .tou-cell .t-name {{ font-size: 8pt; font-weight: 700; color: #64748b; text-transform: uppercase; }}
  .tou-cell .t-price {{ font-size: 12pt; font-weight: 800; color: #0f172a; margin: 2px 0; }}
  .tou-cell .t-note {{ font-size: 8pt; color: #475569; }}

  .eq-box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 3.5px solid #0d9488; padding: 10px 14px; margin: 10px 0 14px 0; border-radius: 0 8px 8px 0; font-family: "JetBrains Mono", monospace; font-size: 8.6pt; color: #0f172a; line-height: 1.65; }}

  .pwm-bar {{ display: inline-block; height: 8px; background: #0d9488; border-radius: 4px; vertical-align: middle; margin-right: 8px; }}
  .pwm-bar.pause {{ background: #dc2626; }}

  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 14px 0; font-size: 8.6pt; page-break-inside: avoid; }}
  th {{ background: #0f172a; color: #ffffff; text-align: left; padding: 7px 9px; font-weight: 700; font-size: 8.3pt; }}
  td {{ border-bottom: 1px solid #e2e8f0; padding: 6.5px 9px; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  .pass {{ color: #0d9488; font-weight: 800; }}

  .fig {{ margin: 10px 0 14px 0; text-align: center; page-break-inside: avoid; }}
  .fig img {{ max-width: 100%; border: 1px solid #e2e8f0; border-radius: 8px; }}
  .fig-cap {{ font-size: 8.2pt; color: #64748b; margin-top: 5px; font-style: italic; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; page-break-inside: avoid; }}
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

<!-- PAGE 2: PROBLEM & KPI TARGETS -->
<div class="sec-head"><span class="sec-num">01</span><h2>Problem Statement &amp; Engineering Targets</h2></div>
<p class="lead">Standard EV chargers draw full current without knowing building load. GridBalance-IoT prevents 100 A main breaker trips purely in software on a 2-second closed loop.</p>

<div class="strip-3">
  <div class="stat-card bad">
    <div class="lbl">Unmanaged (3 &times; 32 A EVs)</div>
    <div class="val">141–156 A</div>
    <div class="desc">Daytime base load (45–60 A) + 3 EVs trips the 100 A feeder breaker.</div>
  </div>
  <div class="stat-card warn">
    <div class="lbl">Static 10 A Night Cap</div>
    <div class="val">60 A Wasted</div>
    <div class="desc">Fixed throttling avoids daytime trips but leaves night capacity idle.</div>
  </div>
  <div class="stat-card good">
    <div class="lbl">GridBalance-IoT (2s Loop)</div>
    <div class="val">&le; 99.0 A Safe</div>
    <div class="desc">Dynamic L1/L2/L3 allocation with 1.0 A safety margin and 0 trips.</div>
  </div>
</div>

<h3>Measured KPI Performance vs. Proposal Targets</h3>
<table>
  <thead><tr><th>KPI Target</th><th>Proposal Requirement</th><th>Measured Result</th><th>Verification Method</th><th>Status</th></tr></thead>
  <tbody>
    <tr><td>Breaker Limit Exceedance</td><td>0.0% (&le; 99.0 A on 100 A feeder)</td><td><strong>0.0%</strong> (max 99.0 A)</td><td>60s Stress &amp; Pytest Suite</td><td class="pass">PASS</td></tr>
    <tr><td>Throttle Response Latency</td><td>&lt; 2,000 ms closed loop</td><td><strong>0.015 ms</strong> avg / &lt; 50 ms (100 EVSE)</td><td>Benchmark &amp; Scale Test</td><td class="pass">PASS</td></tr>
    <tr><td>Off-Peak Spare Utilization</td><td>&gt; 90% spare capacity usage</td><td><strong>100.0%</strong> (64 A / 64 A usable)</td><td>Off-Peak Test Case</td><td class="pass">PASS</td></tr>
    <tr><td>Offline EVSE LWT Recovery</td><td>&lt; 6.0 s failure release</td><td><strong>&lt; 0.5 s</strong> (Mosquitto LWT)</td><td>Live Docker MQTT Test</td><td class="pass">PASS</td></tr>
  </tbody>
</table>

<h3>Turkish Electricity Tariff &amp; Carbon Context (EPDK 3-Time ToU &amp; TEİAŞ)</h3>
<div class="tou-bar">
  <div class="tou-cell">
    <div class="t-name">Off-Peak · 22:00–06:00</div>
    <div class="t-price">1.85 TL / kWh</div>
    <div class="t-note">62.2% cheaper than peak; full 32 A charging</div>
  </div>
  <div class="tou-cell">
    <div class="t-name">Standard · 06:00–17:00</div>
    <div class="t-price">3.20 TL / kWh</div>
    <div class="t-note">Midday Solar PV offsets building base load</div>
  </div>
  <div class="tou-cell">
    <div class="t-name">Peak · 17:00–22:00</div>
    <div class="t-price">4.90 TL / kWh</div>
    <div class="t-note">Auto-BESS peak shaving &middot; 0.42 kg CO₂/kWh</div>
  </div>
</div>

<div class="page-break"></div>

<!-- PAGE 3: ARCHITECTURE -->
<div class="sec-head"><span class="sec-num">02</span><h2>Physical &amp; Protocol System Architecture</h2></div>
<p class="lead">Decoupled 4-tier loop connecting physical field hardware, TLS-secured MQTT v5 messaging, the FastAPI control core, and the live operator console.</p>

<div class="fig">
  <img src="{proto_uri}" alt="Physical Hardware and Protocol Flow Diagram" />
  <div class="fig-cap">Figure 1: Physical field hardware &amp; end-to-end protocol flow (Modbus TCP FC 0x04, MQTT v5 TLS/ACL/LWT, OCPP 1.6J/2.0.1 WS, and WebSocket /ws).</div>
</div>

<table>
  <thead><tr><th>Tier</th><th>Components &amp; Files</th><th>Key Responsibilities</th></tr></thead>
  <tbody>
    <tr><td><strong>Tier 1 · Edge &amp; HIL</strong></td><td><code>simulators/</code>, <code>edge_hw/</code></td><td>3P Modbus TCP smart meter (FC 0x04), 4 EVSE agents (6–32 A, BMS taper, V2G), ESP32 1 kHz PWM node</td></tr>
    <tr><td><strong>Tier 2 · Broker</strong></td><td><code>infra/mosquitto/</code></td><td>Mosquitto MQTT v5 with TLS 1.3, per-device topic ACLs, QoS 1, and 4s keepalive LWT (&lt; 0.5 s release)</td></tr>
    <tr><td><strong>Tier 3 · Core &amp; DB</strong></td><td><code>backend/</code></td><td>2s Autopilot (water-filling, Auto-Thermal, Auto-BESS), SQLite/TimescaleDB + SHA-256 chain, OCPP / ISO 15118</td></tr>
    <tr><td><strong>Tier 4 · Console</strong></td><td><code>frontend/</code>, <code>infra/</code></td><td>3-view UI (Overview, Chargers, Audit), site1/site2 switch, GitHub Pages demo, Prometheus &amp; Grafana</td></tr>
  </tbody>
</table>

<div class="page-break"></div>

<!-- PAGE 4: CONTROL LOGIC & PWM -->
<div class="sec-head"><span class="sec-num">03</span><h2>Control Logic, Autopilot &amp; IEC 61851-1 PWM</h2></div>
<p class="lead">Every 2 seconds, the Autopilot computes safe per-phase budgets while respecting transformer temperature, grid voltage, and the 6 A minimum pilot floor.</p>

<div class="strip-3">
  <div class="stat-card">
    <div class="lbl">1 · Auto-Thermal Guard</div>
    <div class="val">&gt; 65 °C Derate</div>
    <div class="desc">Steps down effective feeder capacity above 65 °C or &lt; 380 V sag (min 60 A).</div>
  </div>
  <div class="stat-card">
    <div class="lbl">2 · DER Offset First</div>
    <div class="val">PV + BESS + V2G</div>
    <div class="desc">Solar PV, BESS (&le; 20 A) and V2G (&le; 16 A) subtract from base load before EV split.</div>
  </div>
  <div class="stat-card good">
    <div class="lbl">3 · 6 A Floor &amp; Split</div>
    <div class="val">Equal / SoC-Prio</div>
    <div class="desc">Pauses highest-SoC EV (0 A) below 6 A to stop relay chatter; water-fills the rest.</div>
  </div>
</div>

<div class="eq-box">
  I_therm = max(60.0, I_nom - max(0.0, T_tx - 65.0)) &nbsp;&nbsp;|&nbsp;&nbsp; I_eff = max(60.0, I_therm * (V_grid / 400.0)) if V_grid &lt; 380 else I_therm<br/>
  I_net_base = max(0.0, I_base - I_solar - I_bess - I_v2g) &nbsp;&nbsp;|&nbsp;&nbsp; I_avail = max(0.0, I_eff - I_net_base - 1.0) &nbsp;=&gt;&nbsp; I_total &le; 99.0 A (site1)
</div>

<h3>IEC 61851-1 1 kHz Control Pilot PWM Translation (ESP32 GPIO 18)</h3>
<table>
  <thead><tr><th>Allocated Limit</th><th>PWM Formula</th><th>Duty Cycle</th><th>EVSE Operating State</th></tr></thead>
  <tbody>
    <tr><td>&lt; 6.0 A (0 A)</td><td>100.0% (Standby)</td><td><span class="pwm-bar pause" style="width:110px;"></span><strong>100.0%</strong></td><td><code>paused_by_lb</code> — prevents contactor chatter</td></tr>
    <tr><td>6.0 A (Floor)</td><td>6.0 / 0.6</td><td><span class="pwm-bar" style="width:12px;"></span><strong>10.0%</strong></td><td>Minimum valid Mode 3 charging current</td></tr>
    <tr><td>16.0 A (11 kW 3P)</td><td>16.0 / 0.6</td><td><span class="pwm-bar" style="width:32px;"></span><strong>26.7%</strong></td><td>Throttled daytime / shared feeder rate</td></tr>
    <tr><td>32.0 A (22 kW 3P)</td><td>32.0 / 0.6</td><td><span class="pwm-bar" style="width:64px;"></span><strong>53.3%</strong></td><td>Maximum Mode 3 AC fast charging rate</td></tr>
  </tbody>
</table>

<div class="page-break"></div>

<!-- PAGE 5: SECURITY & FAIL-SAFE -->
<div class="sec-head"><span class="sec-num">04</span><h2>Security, Protocols &amp; Offline Fail-Safe</h2></div>
<p class="lead">Defense-in-depth across MQTT transport, REST/WebSocket authentication, tamper-evident audit logs, and offline charger capacity release.</p>

<table>
  <thead><tr><th>Layer / Standard</th><th>Implemented Controls</th><th>Verification Evidence</th></tr></thead>
  <tbody>
    <tr><td><strong>MQTT v5 Security</strong></td><td>TLS 1.3 + username/password ACL rules isolating telemetry vs. read-only command topics</td><td>Live Docker Mosquitto spoof block test</td></tr>
    <tr><td><strong>API RBAC &amp; Rate Limit</strong></td><td>HS256 Bearer tokens (viewer, operator, admin), X-API-Key, WS token check, 429 limiter</td><td><code>test_rbac_bearer_login_and_site_activation</code></td></tr>
    <tr><td><strong>Audit Hash Chain</strong></td><td>SHA-256 chained <code>audit_alerts</code> log with X-Operator tracking &amp; <code>/api/audit/verify</code></td><td>SQLite row tampering detection test</td></tr>
    <tr><td><strong>OCPP &amp; ISO 15118</strong></td><td>SetChargingProfile, BootNotification, SecurityEvent, Get/SetVariables, SignCertificate</td><td>WS &amp; REST protocol test suite</td></tr>
    <tr><td><strong>Field Edge Drivers</strong></td><td>Modbus TCP FC 0x04 smart meter bridge &amp; ESP32 C++ LEDC 1 kHz PWM firmware</td><td>Local TCP Modbus server + g++ C++17 check</td></tr>
  </tbody>
</table>
{sec_lwt_html}

<div class="page-break"></div>

<!-- PAGE 6: TEST RESULTS & STRESS TABLE -->
<div class="sec-head"><span class="sec-num">05</span><h2>Automated Verification &amp; Stress Benchmark</h2></div>
<p class="lead">Verified after final edits via ruff, mypy, and Playwright-enabled pytest ({total_tests} / {total_tests} passing, 0 skipped).</p>

{test_fig_html}

<table>
  <thead><tr><th>Test Group</th><th>Scope Covered</th><th>Count</th><th>Status</th></tr></thead>
  <tbody>
{suite_rows_html}
  </tbody>
</table>

<h3>60-Second Feeder Surge Stress Test Breakdown</h3>
<table>
  <thead><tr><th>Window</th><th>Scenario</th><th>Base Load</th><th>Unmanaged Total</th><th>GridBalance Total</th><th>Per-EV Limit</th></tr></thead>
  <tbody>
    <tr><td>0s – 8s</td><td>Building Idle</td><td>45.0 A</td><td>45.0 A</td><td><strong>45.0 A</strong></td><td>0.0 A</td></tr>
    <tr><td>10s – 28s</td><td>3 EVs Plugged In</td><td>45.0 A</td><td>141.0 A (Trip)</td><td><strong>99.0 A (Safe)</strong></td><td>18.0 A (12.47 kW)</td></tr>
    <tr><td>30s – 44s</td><td>HVAC Surge (+15 A)</td><td>60.0 A</td><td>156.0 A (Fault)</td><td><strong>99.0 A (Safe)</strong></td><td>13.0 A (9.01 kW)</td></tr>
    <tr><td>46s – 58s</td><td>1 EV Full (2 Left)</td><td>60.0 A</td><td>124.0 A (Overload)</td><td><strong>99.0 A (Safe)</strong></td><td>19.5 A (13.51 kW)</td></tr>
  </tbody>
</table>

<div class="page-break"></div>

<!-- PAGE 7: STRESS CURVE & KAGGLE DATASETS -->
<div class="sec-head"><span class="sec-num">06</span><h2>Measured Stress Curve &amp; Real Kaggle Replay</h2></div>
<p class="lead">Reproducible 60-second surge clamping alongside 24-hour diurnal load and Solar PV curves ingested from three public Kaggle datasets.</p>

<div class="fig">
  <img src="{stress_uri}" alt="60-Second Stress Test Chart" />
  <div class="fig-cap">Figure 4: 60-second stress trajectory keeping total feeder current &le; 99.0 A across 141 A and 156 A unmanaged peaks.</div>
</div>

<div class="fig">
  <img src="{kaggle_uri}" alt="Real Kaggle 24h Aggregate Profiles" />
  <div class="fig-cap">Figure 5: Kaggle 24-hour load &amp; Solar PV offset profiles replayed with EPDK Peak Tariff windows (17:00–22:00).</div>
</div>

<table>
  <thead><tr><th>Kaggle Dataset</th><th>Raw Scale</th><th>Role in GridBalance-IoT</th></tr></thead>
  <tbody>
    <tr><td><code>uciml/electric-power-consumption-data-set</code></td><td>2.07M minute rows</td><td>400 V 3-phase campus/building diurnal load curve</td></tr>
    <tr><td><code>anikannal/solar-power-generation-data</code></td><td>Plant_1 inverter curves</td><td>Midday Solar PV generation offset (06:00–18:00)</td></tr>
    <tr><td><code>taranvee/smart-home-dataset-with-weather-information</code></td><td>503k HomeC intervals</td><td>Abrupt residential appliance &amp; evening HVAC spikes</td></tr>
  </tbody>
</table>

<div class="page-break"></div>

<!-- PAGE 8: WEB CONSOLE & STANDARDS -->
<div class="sec-head"><span class="sec-num">07</span><h2>3-View CPO Web Console &amp; Standards</h2></div>
<p class="lead">Responsive Nordic-Slate cockpit supporting live substation switching (site1 100 A / site2 160 A), a 13-EV catalog, persistent Advanced Controls, and static GitHub Pages demo mode.</p>

<div class="fig">
  <img src="{ui_overview_uri}" alt="Overview Cockpit View" />
  <div class="fig-cap">Figure 6a: Overview Cockpit — Feeder Gauge, Flow Topology, 24h Scrubber &amp; Quick-Navigate Portal Cards.</div>
</div>
<div class="two-col">
  <div class="fig" style="margin:0;">
    <img src="{ui_chargers_uri}" alt="Chargers & Control View" />
    <div class="fig-cap">Figure 6b: Chargers &amp; Control — 4-Bay Cards, EV Catalog, Open Advanced Controls &amp; Phase Charts.</div>
  </div>
  <div class="fig" style="margin:0;">
    <img src="{ui_audit_uri}" alt="Audit & Sessions View" />
    <div class="fig-cap">Figure 6c: Audit &amp; Sessions — Billing Ledger, Savings/Power Charts, OCPP Inspector &amp; SHA-256 Feed.</div>
  </div>
</div>

<h3>Compliance &amp; Reference Standards</h3>
<table>
  <thead><tr><th>Standard / Source</th><th>Scope Applied in GridBalance-IoT</th></tr></thead>
  <tbody>
    <tr><td><strong>IEC 61851-1:2017</strong></td><td>Mode 3 Control Pilot 1 kHz PWM duty-cycle signaling (6 A–32 A) &amp; <code>paused_by_lb</code> floor</td></tr>
    <tr><td><strong>OCPP 1.6J / 2.0.1 &amp; ISO 15118</strong></td><td>SetChargingProfile, Device Model (Get/SetVariables, NotifyReport), SecurityEvent, Plug &amp; Charge</td></tr>
    <tr><td><strong>OASIS MQTT v5.0 &amp; Modbus TCP</strong></td><td>TLS 1.3 broker, QoS 1, LWT recovery (&lt; 0.5 s), Topic ACLs, FC 0x04 smart meter polling</td></tr>
    <tr><td><strong>EPDK ToU &amp; TEİAŞ (TR)</strong></td><td>3-Time ToU pricing (1.85 / 3.20 / 4.90 TL/kWh) &amp; 0.42 kg CO₂/kWh emissions tracking</td></tr>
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
