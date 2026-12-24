"""Generate deliverables/sunum.pdf: Slide-by-slide English presenter script & cue guide."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

SLIDE_SCRIPTS: list[dict[str, object]] = [
    {
        "num": 1,
        "title": "Hero Cover — GridBalance-IoT (v{version})",
        "speaker": "Berat Erol Çelik · 20s",
        "say": (
            "Good afternoon Dr. Wasim and everyone. We are presenting GridBalance-IoT, our COM473 capstone "
            "project—a closed-loop, software-defined Smart EV Charging Load Balancing System running on a 2-second "
            "control cadence with autonomous Autopilot, OCPP 2.0.1, ISO 15118, and {passed} passing automated tests."
        ),
        "cues": [
            "Introduce team roles briefly: Berat (Control Core), Umut (Edge/MQTT/OCPP), Elif Yaren (4-View CPO UI).",
            "Point out Release v{version} badge and the live GitHub Pages zero-install console.",
        ],
        "action": "Gesture to the project title and EV charging schematic on the right.",
    },
    {
        "num": 2,
        "title": "01 • Problem Statement — The Multi-EV Breaker Bottleneck",
        "speaker": "Berat Erol Çelik · 35s",
        "say": (
            "Commercial buildings typically run on a 100 A three-phase main feeder. During daytime, HVAC and "
            "building appliances already consume around 45 A. If three 32 A EVs plug in without coordination, total "
            "demand hits 141 A—or 156 A during an HVAC surge—instantly tripping the breaker. Conversely, static 10 A caps "
            "waste 60 A of overnight capacity. GridBalance-IoT solves this dynamically in software without transformer upgrades."
        ),
        "cues": [
            "Compare Unmanaged (141 A Trip) vs. Static 10 A (60 A Wasted) vs. GridBalance-IoT (<= 99 A Safe).",
            "Emphasize zero hardware transformer upgrade CAPEX.",
        ],
        "action": "Point to the red 141 A overload bar and the teal <= 99 A safe card.",
    },
    {
        "num": 3,
        "title": "02 • Adaptive Allocation — Real-Time Capacity & Autopilot",
        "speaker": "Berat Erol Çelik · 35s",
        "say": (
            "Every two seconds, our Autopilot engine adapts charger budgets to real-time feeder headroom. At night, "
            "EVs receive the full 32 A; during daytime peaks, vehicles receive ~17 A; and during an HVAC surge, "
            "chargers throttle cleanly to 13 A. Above equal split, our balancer tracks independent L1/L2/L3 phase budgets, "
            "pauses highest-SoC EVs under the 6 A IEC floor, and derates automatically above 65 °C."
        ),
        "cues": [
            "Highlight dynamic EV Plug/Unplug + Base Load capacity reactivity.",
            "Note IEC 61851-1 6 A minimum pilot floor prevents contactor relay oscillation.",
        ],
        "action": "Scan left-to-right across Night (32 A), Daytime (17 A), and HVAC Surge (13 A).",
    },
    {
        "num": 4,
        "title": "03 • Production Scope — Full-Stack Control + HIL",
        "speaker": "Umut Odabaş · 30s",
        "say": (
            "While our early prototype focused on simulation, the final v{version} release delivers full-stack production "
            "engineering: async virtual edge agents alongside real Modbus TCP smart meter polling and ESP32 1 kHz PWM "
            "firmware, MQTT v5 + OCPP 2.0.1 + ISO 15118 protocols, TimescaleDB persistence, and {total} green CI tests."
        ),
        "cues": [
            "Stress Hardware-in-the-Loop readiness (edge_hw/modbus_meter.py & esp32_cp_pwm.ino).",
            "Mention zero-install live web console hosted directly on GitHub Pages.",
        ],
        "action": "Highlight the three production pillars: Edge/HIL, Protocols, and Web UI/CI.",
    },
    {
        "num": 5,
        "title": "04 • System Architecture — 2-Second Closed Loop",
        "speaker": "Umut Odabaş · 40s",
        "say": (
            "Our architecture isolates responsibilities into four tiers. Tier 1 comprises EVSE simulators and hardware "
            "nodes; Tier 2 is our Mosquitto MQTT v5 TLS broker; Tier 3 is the FastAPI Control Core executing the "
            "2-second Autopilot formula shown at the bottom—computing thermal-derated effective capacity minus net base "
            "load after Solar, BESS, and V2G, plus a strict 1 A safety margin; and Tier 4 is our 4-view CPO UI and Grafana."
        ),
        "cues": [
            "Read the headroom formula clearly: I_avail = max(0, I_eff(T_tx, V) - (I_base - I_solar - I_bess - I_v2g) - 1 A).",
            "Mention Prometheus /metrics and Grafana provisioning.",
        ],
        "action": "Trace left-to-right from Tier 1 to Tier 4, then point at the dark formula bar.",
    },
    {
        "num": 6,
        "title": "05 • Security & Fail-Safe — Broker ACLs & LWT Recovery",
        "speaker": "Umut Odabaş · 35s",
        "say": (
            "Protocol-level safety is enforced at the broker. First, Mosquitto TLS 1.3 and per-device ACL rules isolate "
            "each charger's topics so a compromised charger cannot spoof another unit's current limit. Second, MQTT v5 "
            "Last Will and Testament detects an unexpected disconnect in under 0.5 seconds—releasing its 32 A allocation "
            "back to the fleet while the offline charger drops safely to a local 6 A default."
        ),
        "cues": [
            "Left diagram: TLS 1.3 + Per-Device ACL blocks spoofed commands (tested live against Docker Mosquitto).",
            "Right diagram: < 0.5 s LWT release + 6 s local watchdog fallback.",
        ],
        "action": "Point first to the left ACL diagram, then to the right LWT recovery timeline.",
    },
    {
        "num": 7,
        "title": "06 • Application Security — RBAC, Rate Limiting & SHA-256",
        "speaker": "Berat Erol Çelik · 35s",
        "say": (
            "Above MQTT, we harden the API and database layers. Endpoints use stateless HS256 Bearer RBAC across "
            "viewer, operator, and admin roles, plus WebSocket token checks. A sliding-window rate limiter returns "
            "HTTP 429 on floods. Every control event writes to a SHA-256 hash-chained audit table verified via "
            "/api/audit/verify, backed by versioned SQLite and TimescaleDB schema migrations."
        ),
        "cues": [
            "HS256 roles (viewer / operator / admin) + X-Operator audit attribution.",
            "Tamper-evident prev_hash -> entry_hash chain detects any manual SQL row modification.",
        ],
        "action": "Walk top-to-bottom down the 4 badge cards: HS256, 429 Guard, SHA-256, Migrations.",
    },
    {
        "num": 8,
        "title": "07 • Autopilot, DER & Turkey EPDK 3-Time ToU",
        "speaker": "Umut Odabaş · 40s",
        "say": (
            "Instead of forcing operators to tweak thermal or battery sliders manually, Autopilot closes the loop. "
            "Transformer temperature physically heats and cools with feeder load, triggering > 65 °C protection automatically; "
            "Auto-BESS harvests midday Solar PV and discharges up to 20 A at congestion; and V2G lets idle EVs feed back "
            "up to 16 A. Simultaneously, our billing engine tracks Turkey EPDK tariffs and TEİAŞ CO2 savings live."
        ),
        "cues": [
            "Contrast 1.85 TL/kWh Off-Peak vs. 4.90 TL/kWh Peak (62.2% cost savings).",
            "Mention 0.42 kg CO2/kWh avoided and +5m / +15m congestion forecaster.",
        ],
        "action": "Point to the three Autopilot cards first, then the dark EPDK ToU strip below.",
    },
    {
        "num": 9,
        "title": "08 • Field Edge & Protocols — Modbus, ESP32, OCPP 2.0.1",
        "speaker": "Umut Odabaş · 35s",
        "say": (
            "For hardware integration, modbus_meter.py polls 3-phase smart meters over Modbus TCP FC 0x04, while our "
            "ESP32 C++ firmware outputs IEC 61851-1 1 kHz PWM duty cycles on GPIO 18 via LEDC hardware timers. On the "
            "backend, one WebSocket endpoint negotiates both OCPP 1.6J and OCPP 2.0.1—including TransactionEvent, "
            "SetVariables, and ISO 15118 Plug & Charge certificate authorization."
        ),
        "cues": [
            "PWM formula: Duty(%) = I_alloc / 0.6 (e.g., 16 A -> 26.7%, 32 A -> 53.3%).",
            "Verified with live TCP Modbus test server and g++ C++17 firmware syntax check.",
        ],
        "action": "Move across the 2x2 protocol grid: Modbus TCP, ESP32, OCPP 1.6J/2.0.1, ISO 15118.",
    },
    {
        "num": 10,
        "title": "09 • Real Kaggle Datasets & 24h Smart-Meter Replay",
        "speaker": "Elif Yaren Evin · 30s",
        "say": (
            "To validate against non-synthetic demand curves, we ingested three real Kaggle datasets via kagglehub: "
            "2.07 million UCI electric power readings, Plant_1 solar inverter curves, and 503k smart-home intervals. "
            "Here you see 24-hour diurnal load alongside midday PV offsets and the shaded evening EPDK peak window, "
            "which operators can also scrub hour-by-hour or extend via CSV upload."
        ),
        "cues": [
            "Three real datasets: uciml (campus/building), anikannal (solar), taranvee (residential).",
            "CSV drag-and-drop auto-converts W / kW / MW into 400 V 3-phase Amperes.",
        ],
        "action": "Trace the amber PV area (midday) and shaded peak window (17:00-22:00) on the plots.",
    },
    {
        "num": 11,
        "title": "10 • 4-View CPO Web Operator Console (v{version}) + Live Demo",
        "speaker": "Elif Yaren Evin · 60s–90s",
        "say": (
            "Our Nordic-Slate Web Console separates workflows into four full-viewport views. Overview shows the 100 A "
            "radial gauge, live Base Load slider, interactive Feeder-to-EVSE topology, and 3 quick-navigate mini-chart "
            "portals. Chargers & Control gives 4-bay EVSE cards with DLM Cap badges, instant Plug/Unplug reactivity, and "
            "dual 3-phase charts. AI Planner holds the forecast and the 48-slot tariff schedule with one-click Apply "
            "Plan, and Audit & Sessions delivers our 2-column cockpit with Savings charts, SHA-256 alerts, live OCPP "
            "console, and COM473 SLA 100% pass bars."
        ),
        "cues": [
            "Live Demo tip: Click Overview -> Run 60s Stress Test, or adjust Base Load / Unplug EVSE-2 to prove reactivity.",
            "This slide shows 3 cards (Overview, Chargers, Audit); open AI Planner live to show the 48-slot plan and Apply Plan.",
            "Playwright verified at 2560x1440, 1920x1080, and 390x844 mobile with 0 errors and 0 overflow.",
        ],
        "action": "Point across the 3 view cards (Overview, Chargers & Control, Audit & Sessions) left-to-right, then switch browser tab for the live demo including AI Planner.",
    },
    {
        "num": 12,
        "title": "11 • AI Ops Agent (v{version}) — Chat, Guardrails & Autopilot",
        "speaker": "Berat Erol Çelik · 40s",
        "say": (
            "This is the part I am proudest of: the agent panel is a conversation, not a control board. The top "
            "recommendation arrives as a chat bubble with its confidence, its evidence and Apply or Dismiss, and a "
            "question typed by the operator gets an answer in the same thread. Under it sit 13 ranked rules that "
            "fuse the forecast, thermal drift, voltage, imbalance, SoC fleet, tariff and the 24-hour plan. Every "
            "action passes one executor clamped to 6-32 A per charger and 99 A on the feeder, and in Autopilot the "
            "agent applies its own safe actions at most once per five minutes and learns from the measured result."
        ),
        "cues": [
            "Point at the bubble: confidence 84%, the evidence line, and the Apply button.",
            "Stress that Autopilot only changes who presses Apply; the 6-32 A and 99 A limits never change.",
            "Mention the outcome memory: expiring or dismissed advice loses confidence, measured wins gain it.",
        ],
        "action": "Point at the chat screenshot, then at the three pillars on the left.",
    },
    {
        "num": 13,
        "title": "12 • Simulation & Scale Proof — 60s Stress Test & 100 EVSEs",
        "speaker": "Berat Erol Çelik · 35s",
        "say": (
            "This measured 60-second stress trajectory proves fail-safe enforcement under heavy congestion. From idle "
            "45 A, three 32 A EVs plug in at 10 seconds—where unmanaged demand spikes to 141 A—and at 30 seconds a 15 A "
            "HVAC surge pushes unmanaged demand to 156 A. Throughout all stages, GridBalance-IoT stays strictly under "
            "99 A, executing in 0.015 ms average for 4 EVSEs and under 50 ms across 100 mixed EVSEs."
        ),
        "cues": [
            "Over 40x faster than the 2,000 ms closed-loop SLA even at 100-charger scale.",
            "Zero trips above 100 A breaker line across every stress interval.",
        ],
        "action": "Trace the green clamped curve beneath the red 100 A dashed breaker line.",
    },
    {
        "num": 14,
        "title": "13 • Verified Final Results — {passed} / {total} Automated Tests",
        "speaker": "Berat Erol Çelik · 25s",
        "say": (
            "To summarize, GridBalance-IoT v{version} passes {passed} of {total} unit, integration, Playwright E2E, and live Docker "
            "Mosquitto tests with 0.0% breaker exceedance, 0.015 ms loop latency, 100.0% off-peak utilization, and under "
            "0.5-second LWT recovery. Every measured SLA uses under 10% of its allowed budget. Everything is live on "
            "GitHub and GitHub Pages. Thank you—we welcome your questions."
        ),
        "cues": [
            "Reiterate all 4 KPI targets achieved at 100% PASS.",
            "Point out the 100-EVSE cycle (< 50 ms vs 2,000 ms) and LWT recovery (< 0.5 s vs 6.0 s).",
            "Keep coddiom.github.io/GridBalance/ open for any follow-up jury question.",
        ],
        "action": "Point to the 4 headline metric boxes and the live demo URL at the bottom.",
    },
]

QA_ITEMS: list[tuple[str, str]] = [
    (
        "Q1: If MQTT or the internet disconnects, won't chargers keep pulling 32 A and trip the breaker?",
        "No. Two independent guards protect the feeder: Mosquitto LWT drops the offline charger's 32 A reservation "
        "within < 0.5 s on the backend, and locally on the EVSE/ESP32 edge node, a 6-second heartbeat watchdog "
        "automatically falls back to the safe IEC 61851-1 6 A minimum pilot.",
    ),
    (
        "Q2: Why pause the highest-SoC vehicle below 6 A instead of lowering all cars equally to 3 A or 4 A?",
        "Under IEC 61851-1 Mode 3 AC charging, the minimum valid Control Pilot signal is 6 A (10% PWM duty cycle); "
        "anything below 6 A signals an EV to stop charging. By selectively pausing only the highest-SoC EV ("
        "'paused_by_lb'), remaining lower-SoC cars keep charging smoothly without relay chatter.",
    ),
    (
        "Q3: Why make Thermal Guard and BESS Autopilot automatic instead of manual sliders?",
        "In a real Cyber-Physical Energy Management System, operators shouldn't hand-tune transformer cooling or "
        "peak shaving every 2 seconds. Autopilot ties transformer heating physics directly to live feeder Amperes "
        "(auto-derating above 65 °C) and dispatches BESS up to 20 A during congestion automatically.",
    ),
    (
        "Q4: Can this connect to real physical chargers and smart meters instead of simulators?",
        "Yes. Tier 1 is decoupled cleanly behind MQTT v5 and WebSockets: edge_hw/modbus_meter.py polls physical 3-phase "
        "meters via Modbus TCP (FC 0x04), edge_hw/esp32_cp_pwm.ino drives 1 kHz PWM pilot hardware on ESP32 GPIO 18, "
        "and backend/ocpp_ws.py speaks standard OCPP 1.6J and OCPP 2.0.1 JSON-over-WebSocket.",
    ),
    (
        "Q5: How do you guarantee telemetry and audit logs weren't tampered with?",
        "Mosquitto enforces TLS 1.3 + per-device topic ACLs, REST endpoints enforce HS256 RBAC roles + 429 rate limits, "
        "and every alert/override row is SHA-256 hash-chained (prev_hash -> entry_hash) with live verification via /api/audit/verify.",
    ),
]


def _fill_placeholders(html: str) -> str:
    """Replace the {total} / {version} placeholders with the live suite statistics."""
    from scripts.submission_stats import category_counts, run_summary
    from shared.config import APP_VERSION

    total, _ = category_counts()
    passed = run_summary()["passed"]
    return (
        html.replace("{total}", str(total))
        .replace("{passed}", str(passed))
        .replace("{version}", APP_VERSION)
        .replace("{slides}", str(len(SLIDE_SCRIPTS)))
    )


def render_sunum_pdf(thumbs_dir: Path, out_pdf: Path) -> Path:
    """Render deliverables/sunum.pdf with per-slide visual thumbnails & English speech scripts."""
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_pdf.with_suffix(".html")

    cards_html: list[str] = []
    for s in SLIDE_SCRIPTS:
        num = int(str(s["num"]))
        thumb_path = thumbs_dir / f"slide-{num:02d}.jpg"
        thumb_html = (
            f'<img class="thumb" src="{thumb_path.resolve().as_uri()}" alt="Slide {num}" />'
            if thumb_path.exists()
            else f'<div class="thumb-miss">Slide {num}</div>'
        )
        bullets = "".join(f"<li>{c}</li>" for c in s["cues"])  # type: ignore[attr-defined]
        cards_html.append(
            f"""
            <article class="cue-card">
              <div class="cue-left">
                {thumb_html}
                <div class="cue-meta">
                  <span class="badge-num">SLIDE {num} / {len(SLIDE_SCRIPTS)}</span>
                  <span class="badge-spk">{s["speaker"]}</span>
                </div>
                <div class="action-box"><strong>Pointer / Demo Cue:</strong> {s["action"]}</div>
              </div>
              <div class="cue-right">
                <h3>{s["title"]}</h3>
                <div class="say-box">
                  <div class="say-lbl">What to Say (English Script)</div>
                  <p>&ldquo;{s["say"]}&rdquo;</p>
                </div>
                <ul class="cues">{bullets}</ul>
              </div>
            </article>
            """
        )

    qa_html = "".join(
        f"""
        <div class="qa-card">
          <div class="qa-q">{q}</div>
          <div class="qa-a">{a}</div>
        </div>
        """
        for q, a in QA_ITEMS
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>GridBalance-IoT · Presenter Script & Slide Guide (sunum.pdf)</title>
<style>
  @page {{
    size: A4;
    margin: 13mm 14mm 15mm 14mm;
    @bottom-left {{ content: "GridBalance-IoT v{{version}} · COM473 English Defense Script"; font-size: 8pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 8pt; color: #64748b; font-family: "Plus Jakarta Sans", Arial, sans-serif; }}
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Plus Jakarta Sans", "Segoe UI", Arial, sans-serif; color: #0f172a; line-height: 1.45; font-size: 9.2pt; background: #ffffff; }}
  .banner {{
    background: linear-gradient(135deg, #0f172a 0%, #0d4b5e 100%);
    color: #f8fafc; border-radius: 10px; padding: 14px 16px; margin-bottom: 11px;
  }}
  .banner-tag {{ font-size: 8pt; font-weight: 700; letter-spacing: 0.08em; color: #5eead4; text-transform: uppercase; }}
  .banner h1 {{ font-size: 16pt; font-weight: 800; margin: 3px 0 4px 0; }}
  .banner p {{ font-size: 8.8pt; color: #cbd5e1; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 12px; }}
  .info-box {{ border: 1px solid #cbd5e1; background: #f8fafc; border-radius: 8px; padding: 9px 11px; }}
  .info-box h4 {{ font-size: 9pt; color: #0369a1; margin-bottom: 5px; text-transform: uppercase; letter-spacing: 0.04em; }}
  .info-box ul {{ margin-left: 15px; font-size: 8.4pt; color: #334155; }}
  .info-box li {{ margin-bottom: 3px; }}

  .cue-card {{
    display: grid; grid-template-columns: 58mm 1fr; gap: 10px;
    border: 1px solid #cbd5e1; border-radius: 9px; padding: 9px 10px;
    margin-bottom: 9px; background: #ffffff; page-break-inside: avoid;
  }}
  .cue-left {{ display: flex; flex-direction: column; gap: 5px; }}
  .thumb {{ width: 100%; border-radius: 5px; border: 1px solid #94a3b8; display: block; }}
  .thumb-miss {{ width: 100%; height: 32mm; background: #e2e8f0; display:flex; align-items:center; justify-content:center; border-radius:5px; }}
  .cue-meta {{ display: flex; justify-content: space-between; align-items: center; gap: 4px; flex-wrap: wrap; }}
  .badge-num {{ background: #0f172a; color: #5eead4; font-weight: 800; font-size: 7.4pt; padding: 2px 6px; border-radius: 4px; }}
  .badge-spk {{ background: #e0f2fe; color: #0369a1; font-weight: 700; font-size: 7.4pt; padding: 2px 6px; border-radius: 4px; }}
  .action-box {{ background: #f0fdfa; border: 1px solid #99f6e4; border-radius: 5px; padding: 4px 6px; font-size: 7.6pt; color: #115e59; }}

  .cue-right h3 {{ font-size: 10.2pt; font-weight: 800; color: #0f172a; margin-bottom: 5px; border-bottom: 1.5px solid #e2e8f0; padding-bottom: 3px; }}
  .say-box {{ background: #f8fafc; border-left: 3px solid #0d9488; border-radius: 0 6px 6px 0; padding: 6px 8px; margin-bottom: 5px; }}
  .say-lbl {{ font-size: 7.2pt; font-weight: 800; text-transform: uppercase; color: #0d9488; letter-spacing: 0.05em; margin-bottom: 2px; }}
  .say-box p {{ font-size: 8.6pt; color: #0f172a; line-height: 1.42; }}
  .cues {{ margin-left: 15px; font-size: 8.1pt; color: #475569; }}
  .cues li {{ margin-bottom: 2px; }}

  .section-h {{ font-size: 12pt; font-weight: 800; color: #0f172a; border-bottom: 2px solid #0d9488; padding-bottom: 3px; margin: 10px 0 8px 0; page-break-before: always; }}
  .qa-card {{ border: 1px solid #cbd5e1; border-radius: 7px; padding: 8px 10px; margin-bottom: 7px; background: #f8fafc; page-break-inside: avoid; }}
  .qa-q {{ font-weight: 800; color: #0369a1; font-size: 9pt; margin-bottom: 3px; }}
  .qa-a {{ font-size: 8.5pt; color: #1e293b; }}
</style>
</head>
<body>

<div class="banner">
  <div class="banner-tag">COM473 CAPSTONE DEFENSE · PRESENTER SCRIPT &amp; CUE GUIDE (sunum.pdf)</div>
  <h1>GridBalance-IoT (v{{version}}) — Slide-by-Slide English Speech Guide</h1>
  <p>Matched 1-to-1 with the {{slides}}-slide Final Presentation · Total Defense Pacing: ~8–10 Minutes (Slides ~6 min + Live Demo ~2 min + Jury Q&amp;A ~2 min)</p>
</div>

<div class="grid-2">
  <div class="info-box">
    <h4>Recommended Speaker Split</h4>
    <ul>
      <li><strong>Slides 1–3, 7, 12–14:</strong> Berat Erol Çelik (Problem, Core Engine, RBAC/Audit, AI Agent, Stress/KPIs)</li>
      <li><strong>Slides 4–6, 8–9:</strong> Umut Odabaş (Scope, 4-Tier Arch, MQTT ACL/LWT, Autopilot DER, Edge/OCPP)</li>
      <li><strong>Slides 10–11 &amp; Live Demo:</strong> Elif Yaren Evin (Kaggle Replay, 4-View CPO UI Walkthrough)</li>
    </ul>
  </div>
  <div class="info-box">
    <h4>Live Demo Quick Runbook (Slide 11)</h4>
    <ul>
      <li>Open <code>coddiom.github.io/GridBalance/</code> (or local <code>uv run python scripts/run_demo.py</code>)</li>
      <li><strong>Overview:</strong> Drag <em>Base Load</em> slider or click <em>Run 60s Stress Test</em> -> feeder stays &le; 99 A.</li>
      <li><strong>Chargers &amp; Control:</strong> Click <em>Unplug / Plug EV</em> -> watch <em>DLM Cap</em> &amp; charts rebalance live.</li>
      <li><strong>AI Planner:</strong> Show the 48-slot forecast and click <em>Apply Plan</em> -> sync EVSE schedules and OCPP caps.</li>
      <li><strong>Audit &amp; Sessions:</strong> Point at <em>SHA-256: Valid</em>, Savings charts, &amp; <em>COM473 SLA 100% PASS</em>.</li>
    </ul>
  </div>
</div>

{"".join(cards_html)}

<h2 class="section-h">Jury Q&amp;A Cheat Sheet (English Ready Answers)</h2>
{qa_html}

<div class="info-box" style="margin-top:8px;">
  <h4>1-Minute Pre-Defense Checklist</h4>
  <ul>
    <li>Verify tab open at <code>https://coddiom.github.io/GridBalance/</code> (Light Mode, EN language, <code>Autopilot: ON</code>).</li>
    <li>Keep <code>deliverables/GridBalance-IoT_Final_Presentation.pptx</code> open in full-screen presenter mode &amp; keep this <code>sunum.pdf</code> on tablet/phone.</li>
    <li>Stay calm, speak slowly at technical formulas/metrics (<strong>0.0% exceedance</strong>, <strong>0.015 ms</strong>, <strong>{{passed}}/{{total}} passing tests</strong>), and always keep timer within ~8–10 minutes.</li>
  </ul>
</div>

</body>
</html>"""

    html_path.write_text(_fill_placeholders(html), encoding="utf-8")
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
