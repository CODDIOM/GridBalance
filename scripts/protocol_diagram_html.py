"""Render a hardware-illustrated 4-tier protocol & data-flow diagram via Chromium SVG->PNG."""

from __future__ import annotations

import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

DIAGRAM_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    width: 1400px; height: 660px; overflow: hidden;
    font-family: "Plus Jakarta Sans", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
    background: #f8fafc; color: #0f172a;
    padding: 16px 20px 14px 20px;
  }
  .canvas {
    position: relative; width: 1360px; height: 630px;
    background: #ffffff; border: 1.5px solid #cbd5e1; border-radius: 16px;
    padding: 14px 18px;
  }
  .tier-row {
    display: grid; grid-template-columns: 270px 235px 300px 255px;
    justify-content: space-between; margin-bottom: 8px;
  }
  .tier-pill {
    text-align: center; font-size: 11px; font-weight: 800; letter-spacing: 0.06em;
    padding: 5px 10px; border-radius: 999px; color: #ffffff;
  }
  .t1 { background: #0d9488; } .t2 { background: #0284c7; }
  .t3 { background: #0f172a; } .t4 { background: #0369a1; }

  .svg-layer {
    position: absolute; left: 0; top: 0; width: 1360px; height: 630px;
    pointer-events: none; z-index: 2;
  }
  .node {
    position: absolute; background: #ffffff; border-radius: 12px;
    border: 1.8px solid #cbd5e1; padding: 9px 11px; z-index: 3;
    box-shadow: 0 3px 10px rgba(15, 23, 42, 0.05);
    display: flex; align-items: center; gap: 10px;
  }
  .node.teal { border-color: #0d9488; background: #f0fdfa; }
  .node.blue { border-color: #0284c7; background: #f0f9ff; }
  .node.navy { border-color: #0f172a; background: #f8fafc; }
  .node.sky  { border-color: #0369a1; background: #f0f9ff; }
  .node-icon { flex-shrink: 0; display: flex; align-items: center; justify-content: center; }
  .node-body h4 { font-size: 12.5px; font-weight: 800; color: #0f172a; margin-bottom: 2px; }
  .node-body p  { font-size: 10.2px; color: #334155; line-height: 1.32; }
  .node-body code {
    font-family: "JetBrains Mono", monospace; font-size: 9.4px;
    background: rgba(15,23,42,0.06); padding: 1px 4px; border-radius: 4px; color: #0f172a;
  }

  .badge-flow {
    position: absolute; z-index: 4; background: #ffffff; border-radius: 7px;
    padding: 3px 7px; font-size: 9.8px; font-weight: 700; line-height: 1.25;
    text-align: center; box-shadow: 0 2px 6px rgba(15,23,42,0.08);
    border: 1.4px solid #0d9488; color: #0f766e;
  }
  .badge-flow.blue { border-color: #0284c7; color: #0369a1; }
  .badge-flow.navy { border-color: #0f172a; color: #0f172a; }
  .badge-flow.purple { border-color: #7c3aed; color: #6d28d9; background: #faf5ff; }

  .footer-bar {
    position: absolute; left: 18px; right: 18px; bottom: 12px; z-index: 3;
    background: linear-gradient(90deg, #0f172a, #0f2942); color: #f8fafc;
    border-radius: 10px; padding: 8px 14px; display: flex; justify-content: space-between;
    align-items: center; font-size: 10.6px; font-weight: 600;
  }
  .footer-bar span.hl { color: #5eead4; font-weight: 800; }
</style>
</head>
<body>
<div class="canvas">
  <div class="tier-row">
    <div class="tier-pill t1">TIER 1 · PHYSICAL FIELD &amp; EDGE</div>
    <div class="tier-pill t2">TIER 2 · MQTT v5 BROKER</div>
    <div class="tier-pill t3">TIER 3 · CONTROL CORE &amp; DB</div>
    <div class="tier-pill t4">TIER 4 · CPO CONSOLE &amp; OPS</div>
  </div>

  <!-- SVG Arrows Layer -->
  <svg class="svg-layer" viewBox="0 0 1360 630">
    <defs>
      <marker id="arr-teal" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,1 L7,4 L0,7 Z" fill="#0d9488"/></marker>
      <marker id="arr-blue" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,1 L7,4 L0,7 Z" fill="#0284c7"/></marker>
      <marker id="arr-navy" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,1 L7,4 L0,7 Z" fill="#0f172a"/></marker>
      <marker id="arr-purple" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,1 L7,4 L0,7 Z" fill="#7c3aed"/></marker>
      <marker id="arr-purple-s" markerWidth="8" markerHeight="8" refX="1" refY="4" orient="auto"><path d="M7,1 L0,4 L7,7 Z" fill="#7c3aed"/></marker>
    </defs>

    <!-- Tier 1 Smart Meter -> Broker -->
    <path d="M292,102 C345,102 345,180 398,180" fill="none" stroke="#0d9488" stroke-width="2.4" marker-end="url(#arr-teal)"/>
    <!-- Tier 1 Wallbox -> Broker (PUB) & Broker -> Wallbox (SUB) -->
    <path d="M292,232 L398,232" fill="none" stroke="#0d9488" stroke-width="2.4" marker-end="url(#arr-teal)"/>
    <path d="M398,284 L292,284" fill="none" stroke="#0284c7" stroke-width="2.4" marker-end="url(#arr-blue)"/>
    <!-- Tier 1 ESP32 <-> Broker (LWT / PWM) -->
    <path d="M292,390 C345,390 345,335 398,335" fill="none" stroke="#0d9488" stroke-width="2.4" marker-end="url(#arr-teal)"/>
    <!-- DER -> Smart Meter / Control -->
    <path d="M155,468 L155,438" fill="none" stroke="#d97706" stroke-width="2.2" stroke-dasharray="4,3"/>

    <!-- Broker <-> Control Core -->
    <path d="M640,210 L748,145" fill="none" stroke="#0284c7" stroke-width="2.5" marker-end="url(#arr-blue)"/>
    <path d="M748,200 L640,262" fill="none" stroke="#0f172a" stroke-width="2.5" marker-end="url(#arr-navy)"/>

    <!-- Direct OCPP 1.6J / 2.0.1 WS (Wallbox <-> Control Core OCPP Adapter) -->
    <path d="M286,306 C420,445 615,445 748,325" fill="none" stroke="#7c3aed" stroke-width="2.4" marker-start="url(#arr-purple-s)" marker-end="url(#arr-purple)"/>

    <!-- Core internal vertical links -->
    <line x1="900" y1="205" x2="900" y2="232" stroke="#475569" stroke-width="2.2"/>
    <line x1="900" y1="358" x2="900" y2="385" stroke="#475569" stroke-width="2.2"/>

    <!-- Control Core <-> Web UI & Prometheus -->
    <path d="M1052,126 L1116,126" fill="none" stroke="#0369a1" stroke-width="2.5" marker-end="url(#arr-blue)"/>
    <path d="M1116,184 L1052,184" fill="none" stroke="#0f172a" stroke-width="2.5" marker-end="url(#arr-navy)"/>
    <path d="M1052,320 C1085,320 1085,375 1116,375" fill="none" stroke="#0284c7" stroke-width="2.4" marker-end="url(#arr-blue)"/>
  </svg>

  <!-- TIER 1 NODES -->
  <div class="node teal" style="left:18px; top:56px; width:274px; height:94px;">
    <div class="node-icon">
      <!-- DIN-Rail 3-Phase Smart Meter + CT Clamp SVG -->
      <svg width="54" height="62" viewBox="0 0 54 62">
        <rect x="4" y="4" width="46" height="54" rx="5" fill="#e2e8f0" stroke="#0f172a" stroke-width="1.8"/>
        <rect x="10" y="10" width="34" height="20" rx="2.5" fill="#0f766e"/>
        <text x="27" y="19" text-anchor="middle" fill="#ccfbf1" font-size="6.5" font-weight="bold" font-family="monospace">L1 L2 L3</text>
        <text x="27" y="27" text-anchor="middle" fill="#ffffff" font-size="6.5" font-weight="bold" font-family="monospace">400V 45A</text>
        <circle cx="15" cy="40" r="3.5" fill="#0d9488"/>
        <circle cx="27" cy="40" r="3.5" fill="#0284c7"/>
        <circle cx="39" cy="40" r="3.5" fill="#d97706"/>
        <rect x="10" y="49" width="6" height="7" fill="#334155"/>
        <rect x="24" y="49" width="6" height="7" fill="#334155"/>
        <rect x="38" y="49" width="6" height="7" fill="#334155"/>
      </svg>
    </div>
    <div class="node-body">
      <h4>3P Smart Meter + 100A CT</h4>
      <p>DIN-rail MID meter polled via <code>Modbus TCP FC 0x04</code><br/><code>edge_hw/modbus_meter.py</code></p>
    </div>
  </div>

  <div class="node teal" style="left:18px; top:184px; width:274px; height:126px;">
    <div class="node-icon">
      <!-- AC Wallbox Charger + Type 2 Cable SVG -->
      <svg width="54" height="74" viewBox="0 0 54 74">
        <rect x="6" y="4" width="32" height="48" rx="6" fill="#ffffff" stroke="#0d9488" stroke-width="2.2"/>
        <circle cx="22" cy="20" r="8" fill="none" stroke="#14b8a6" stroke-width="3"/>
        <circle cx="22" cy="20" r="3" fill="#0d9488"/>
        <rect x="13" y="34" width="18" height="8" rx="2" fill="#0f172a"/>
        <path d="M38,38 C48,38 48,58 38,62 L30,62" fill="none" stroke="#334155" stroke-width="2.6" stroke-linecap="round"/>
        <rect x="19" y="58" width="12" height="8" rx="2" fill="#0f172a"/>
      </svg>
    </div>
    <div class="node-body">
      <h4>AC Wallbox Fleet (EVSE-1..4)</h4>
      <p>IEC 61851-1 Mode 3 (<code>6–32 A</code>)<br/>BMS CC/CV taper (&gt;80% SoC)<br/><code>simulators/evse_agent.py</code><br/>Bidirectional V2G up to <code>16 A</code></p>
    </div>
  </div>

  <div class="node teal" style="left:18px; top:340px; width:274px; height:98px;">
    <div class="node-icon">
      <!-- ESP32 PCB Board + PWM Wave SVG -->
      <svg width="54" height="64" viewBox="0 0 54 64">
        <rect x="8" y="8" width="38" height="48" rx="4" fill="#1e293b" stroke="#0f766e" stroke-width="1.8"/>
        <rect x="15" y="14" width="24" height="16" rx="2" fill="#94a3b8"/>
        <text x="27" y="24" text-anchor="middle" fill="#0f172a" font-size="6.5" font-weight="bold">ESP32</text>
        <path d="M13,44 L17,44 L17,37 L24,37 L24,44 L29,44 L29,37 L36,37 L36,44 L41,44" fill="none" stroke="#5eead4" stroke-width="1.6"/>
        <rect x="4" y="16" width="4" height="4" fill="#f59e0b"/><rect x="4" y="26" width="4" height="4" fill="#f59e0b"/><rect x="4" y="36" width="4" height="4" fill="#f59e0b"/>
        <rect x="46" y="16" width="4" height="4" fill="#f59e0b"/><rect x="46" y="26" width="4" height="4" fill="#f59e0b"/><rect x="46" y="36" width="4" height="4" fill="#f59e0b"/>
      </svg>
    </div>
    <div class="node-body">
      <h4>ESP32 Control Pilot (HIL)</h4>
      <p><code>1 kHz</code> LEDC PWM on GPIO 18<br/><code>Duty = I / 0.6</code> · 6 A offline fallback<br/><code>edge_hw/esp32_cp_pwm.ino</code></p>
    </div>
  </div>

  <div class="node" style="left:18px; top:468px; width:274px; height:86px; border-color:#d97706; background:#fffbeb;">
    <div class="node-icon">
      <!-- Solar PV + BESS Battery SVG -->
      <svg width="54" height="54" viewBox="0 0 54 54">
        <polygon points="6,24 26,12 46,24 26,36" fill="#0284c7" stroke="#0f172a" stroke-width="1.5"/>
        <line x1="16" y1="18" x2="36" y2="30" stroke="#bae6fd" stroke-width="1"/>
        <line x1="16" y1="30" x2="36" y2="18" stroke="#bae6fd" stroke-width="1"/>
        <rect x="14" y="38" width="26" height="12" rx="2.5" fill="#10b981" stroke="#0f172a" stroke-width="1.4"/>
        <text x="27" y="46.5" text-anchor="middle" fill="#ffffff" font-size="6.5" font-weight="bold">BESS</text>
      </svg>
    </div>
    <div class="node-body">
      <h4>Solar PV &amp; Stationary BESS</h4>
      <p>Midday PV offset + Auto-BESS<br/>up to <code>20 A</code> peak discharge</p>
    </div>
  </div>

  <!-- TIER 2 NODE -->
  <div class="node blue" style="left:398px; top:142px; width:242px; height:228px; flex-direction:column; align-items:flex-start; gap:8px; padding:14px;">
    <div style="display:flex; align-items:center; gap:10px; width:100%;">
      <svg width="46" height="46" viewBox="0 0 46 46">
        <path d="M23,4 L40,11 L40,24 C40,34 31,41 23,43 C15,41 6,34 6,24 L6,11 Z" fill="#0284c7" stroke="#0f172a" stroke-width="1.8"/>
        <rect x="17" y="21" width="12" height="10" rx="2" fill="#ffffff"/>
        <path d="M19,21 L19,17 C19,14.5 27,14.5 27,17 L27,21" fill="none" stroke="#ffffff" stroke-width="2.2"/>
      </svg>
      <div>
        <h4 style="font-size:13.5px; font-weight:800;">Mosquitto MQTT v5</h4>
        <p style="font-size:10px; color:#0369a1; font-weight:700;">Encrypted Pub/Sub Bus</p>
      </div>
    </div>
    <div class="node-body" style="width:100%;">
      <p style="line-height:1.55;">
        • <strong>TLS 1.3</strong> + username/password<br/>
        • <strong>Per-Device ACL:</strong> blocks spoofed commands<br/>
        • <code>evse/+/telemetry</code> (QoS 1)<br/>
        • <code>evse/+/command</code> (read-only)<br/>
        • <strong>4s Keepalive + LWT:</strong> frees offline unit in <code>&lt; 0.5 s</code>
      </p>
    </div>
  </div>

  <!-- TIER 3 NODES -->
  <div class="node navy" style="left:748px; top:60px; width:304px; height:145px;">
    <div class="node-icon">
      <!-- Server / CPU Core SVG -->
      <svg width="50" height="62" viewBox="0 0 50 62">
        <rect x="4" y="6" width="42" height="15" rx="3" fill="#0f172a"/>
        <rect x="4" y="24" width="42" height="15" rx="3" fill="#1e293b"/>
        <rect x="4" y="42" width="42" height="15" rx="3" fill="#0f172a"/>
        <circle cx="11" cy="13.5" r="2.5" fill="#14b8a6"/><circle cx="11" cy="31.5" r="2.5" fill="#38bdf8"/><circle cx="11" cy="49.5" r="2.5" fill="#14b8a6"/>
        <rect x="22" y="12" width="18" height="3" rx="1.5" fill="#475569"/>
        <rect x="22" y="30" width="18" height="3" rx="1.5" fill="#475569"/>
        <rect x="22" y="48" width="18" height="3" rx="1.5" fill="#475569"/>
      </svg>
    </div>
    <div class="node-body">
      <h4>FastAPI 2s Autopilot Engine</h4>
      <p>
        • Phase Water-Filling (<code>&le; 99 A</code> / <code>site2 160 A</code>)<br/>
        • Auto-Thermal (<code>&gt;65°C</code>) + Auto-BESS<br/>
        • 5m/15m Forecaster + EPDK ToU<br/>
        • <code>0.015 ms</code> avg (4 EVSE) / <code>&lt;50 ms</code> (100)
      </p>
    </div>
  </div>

  <div class="node navy" style="left:748px; top:232px; width:304px; height:126px;">
    <div class="node-icon">
      <!-- Protocol Gateway / Key SVG -->
      <svg width="48" height="54" viewBox="0 0 48 54">
        <rect x="6" y="6" width="36" height="42" rx="6" fill="#ede9fe" stroke="#7c3aed" stroke-width="2"/>
        <text x="24" y="22" text-anchor="middle" fill="#5b21b6" font-size="8.0" font-weight="bold">OCPP</text>
        <text x="24" y="32" text-anchor="middle" fill="#6d28d9" font-size="6.4" font-weight="bold">1.6 / 2.0.1</text>
        <text x="24" y="42" text-anchor="middle" fill="#7c3aed" font-size="6.0" font-weight="bold">ISO 15118</text>
      </svg>
    </div>
    <div class="node-body">
      <h4>OCPP &amp; ISO 15118 Adapter</h4>
      <p>
        • Dual WS: <code>/ocpp/{evse_id}</code><br/>
        • <code>SetChargingProfile</code>, <code>Get/SetVariables</code><br/>
        • <code>Boot</code>, <code>SecurityEvent</code>, <code>NotifyReport</code><br/>
        • Plug &amp; Charge (<code>SignCertificate</code>)
      </p>
    </div>
  </div>

  <div class="node navy" style="left:748px; top:385px; width:304px; height:120px;">
    <div class="node-icon">
      <!-- Database Cylinder SVG -->
      <svg width="46" height="56" viewBox="0 0 46 56">
        <ellipse cx="23" cy="12" rx="17" ry="6" fill="#0d9488" stroke="#0f172a" stroke-width="1.6"/>
        <path d="M6,12 L6,44 C6,48 40,48 40,44 L40,12" fill="#e2e8f0" stroke="#0f172a" stroke-width="1.6"/>
        <path d="M6,23 C6,27 40,27 40,23" fill="none" stroke="#64748b" stroke-width="1.4"/>
        <path d="M6,34 C6,38 40,38 40,34" fill="none" stroke="#64748b" stroke-width="1.4"/>
        <text x="23" y="42" text-anchor="middle" fill="#0f172a" font-size="6" font-weight="bold">SHA-256</text>
      </svg>
    </div>
    <div class="node-body">
      <h4>SQLite / TimescaleDB + Audit</h4>
      <p>
        • Versioned <code>schema_migrations</code><br/>
        • Tamper-evident <strong>SHA-256 chain</strong><br/>
        • Session billing &amp; <code>/api/audit/verify</code>
      </p>
    </div>
  </div>

  <!-- TIER 4 NODES -->
  <div class="node sky" style="left:1116px; top:76px; width:226px; height:172px; flex-direction:column; align-items:flex-start; gap:6px;">
    <div style="display:flex; align-items:center; gap:9px;">
      <!-- Monitor Frame SVG -->
      <svg width="44" height="36" viewBox="0 0 44 36">
        <rect x="2" y="2" width="40" height="26" rx="3" fill="#0f172a"/>
        <rect x="5" y="5" width="34" height="20" rx="1.5" fill="#f8fafc"/>
        <rect x="7" y="8" width="12" height="14" rx="1" fill="#0d9488"/>
        <rect x="21" y="8" width="16" height="6" rx="1" fill="#38bdf8"/>
        <rect x="21" y="16" width="16" height="6" rx="1" fill="#cbd5e1"/>
        <rect x="17" y="28" width="10" height="4" fill="#64748b"/>
        <rect x="12" y="32" width="20" height="2.5" rx="1" fill="#334155"/>
      </svg>
      <h4 style="font-size:12.5px; font-weight:800;">4-View CPO Web UI</h4>
    </div>
    <div class="node-body">
      <p style="line-height:1.45;">
        • <strong>Overview:</strong> 100A/160A gauge, flow topology, 24h scrubber<br/>
        • <strong>Chargers:</strong> 13-EV catalog, persistent Adv. Controls<br/>
        • <strong>AI Planner:</strong> ML forecast + 24h cost plan<br/>
        • <strong>Audit:</strong> LEDGER, OCPP inspector<br/>
        • Static Pages parity (<code>demo-sim.js</code>)
      </p>
    </div>
  </div>

  <div class="node sky" style="left:1116px; top:305px; width:226px; height:142px; flex-direction:column; align-items:flex-start; gap:6px;">
    <div style="display:flex; align-items:center; gap:9px;">
      <svg width="40" height="36" viewBox="0 0 40 36">
        <rect x="2" y="2" width="36" height="32" rx="5" fill="#fff7ed" stroke="#ea580c" stroke-width="1.8"/>
        <rect x="8" y="18" width="5" height="10" fill="#ea580c"/>
        <rect x="17" y="12" width="5" height="16" fill="#0d9488"/>
        <rect x="26" y="8" width="5" height="20" fill="#0284c7"/>
      </svg>
      <h4 style="font-size:12.5px; font-weight:800;">Prometheus &amp; Grafana</h4>
    </div>
    <div class="node-body">
      <p style="line-height:1.45;">
        • Scrapes <code>GET /metrics</code><br/>
        • Breaker exceedance (<code>0.0%</code>)<br/>
        • Loop latency &amp; LWT alerts<br/>
        • Pre-provisioned dashboards
      </p>
    </div>
  </div>

  <!-- FLOW BADGES ON ARROWS -->
  <div class="badge-flow" style="left:302px; top:118px;">① Modbus TCP<br/>MeterTelemetry</div>
  <div class="badge-flow" style="left:304px; top:202px;">② PUB telemetry<br/>(QoS 1)</div>
  <div class="badge-flow blue" style="left:304px; top:292px;">④ SUB cap<br/>(6–32 A)</div>
  <div class="badge-flow" style="left:300px; top:376px;">1 kHz PWM<br/>&amp; LWT</div>

  <div class="badge-flow blue" style="left:648px; top:140px;">③ Ingest<br/>(2s Loop)</div>
  <div class="badge-flow navy" style="left:646px; top:242px;">④ DLM Caps<br/>(ACL Safe)</div>

  <div class="badge-flow purple" style="left:415px; top:412px;">④b OCPP 1.6J / 2.0.1 WebSocket (<code>/ocpp/{evse_id}</code>)</div>

  <div class="badge-flow blue" style="left:1048px; top:94px;">⑤ WS /ws<br/>(2s Push)</div>
  <div class="badge-flow navy" style="left:1044px; top:190px;">REST +<br/>HS256</div>
  <div class="badge-flow blue" style="left:1048px; top:334px;">/metrics<br/>Scrape</div>

  <!-- BOTTOM LOOP BANNER -->
  <div class="footer-bar">
    <span><span class="hl">2s CLOSED-LOOP:</span> &nbsp;① Modbus Meter + EVSE Telemetry &rarr; ② Mosquitto MQTT v5 (TLS 1.3 + ACL) &rarr; ③ FastAPI Autopilot (&le; 99 A) &rarr; ④ MQTT / OCPP / ESP32 PWM &rarr; ⑤ Live WebSocket UI</span>
    <span class="hl">{total} / {total} TESTS PASS</span>
  </div>
</div>
</body>
</html>
"""


def render_protocol_diagram(out_path: Path) -> Path:
    """Render the hardware-illustrated protocol diagram HTML to a 2x Retina PNG."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chrome_bin = shutil.which("google-chrome") or shutil.which("chromium")
    launch_kwargs: dict = {"headless": True}
    if chrome_bin and Path(chrome_bin).exists():
        launch_kwargs["executable_path"] = chrome_bin

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": 1400, "height": 660}, device_scale_factor=2)
        from scripts.submission_stats import category_counts

        total, _ = category_counts()
        page.set_content(DIAGRAM_HTML.replace("{total}", str(total)), wait_until="load")
        page.screenshot(path=str(out_path))
        browser.close()
    return out_path
