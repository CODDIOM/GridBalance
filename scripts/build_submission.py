"""Evolve the COM473 Pre-Presentation PPTX into the 14-slide Final Presentation + PDF + ZIP."""

from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.submission_assets import generate_all_assets  # noqa: E402
from scripts.submission_report_html import render_final_report_pdf  # noqa: E402
from scripts.submission_sunum_pdf import render_sunum_pdf  # noqa: E402

PRE_PPTX = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/.user_uploaded/media_1796661573008_775492db.pptx")
ASSETS_DIR = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/scratch/submission_assets")
EVIDENCE_DIR = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/browser_evidence/d13b7a18-6aa3-4b48-89e0-31781cc92e52")
# Captured from the running console by scripts/capture_ui_evidence.py, so the slides always show
# the current interface instead of a hand-taken screenshot folder.
UI_SHOTS = {
    "overview": ROOT / "deliverables" / "evidence" / "ui_overview.png",
    "chargers": ROOT / "deliverables" / "evidence" / "ui_chargers.png",
    "audit": ROOT / "deliverables" / "evidence" / "ui_audit.png",
    "ai_planner": ROOT / "deliverables" / "evidence" / "ui_ai_planner.png",
    "agent_chat": ROOT / "deliverables" / "evidence" / "ui_agent_chat.png",
}
OUT_DIR = ROOT / "deliverables"

NAVY = RGBColor(15, 23, 42)
BG_LIGHT = RGBColor(244, 247, 251)
WHITE = RGBColor(255, 255, 255)
BORDER = RGBColor(203, 213, 225)
TEXT = RGBColor(15, 23, 42)
MUTED = RGBColor(71, 85, 105)
TEAL = RGBColor(13, 148, 136)
TEAL_SOFT = RGBColor(94, 234, 212)
BLUE = RGBColor(2, 132, 199)
AMBER = RGBColor(217, 119, 6)


def _replace_text(shape, new_text: str) -> None:
    if not shape.has_text_frame or not shape.text_frame.paragraphs:
        return
    p0 = shape.text_frame.paragraphs[0]
    if p0.runs:
        p0.runs[0].text = new_text
        for r in p0.runs[1:]:
            r.text = ""
    else:
        p0.text = new_text


def _add_rect(slide, x: float, y: float, w: float, h: float, fill: RGBColor, border: RGBColor | None = None, rounded: bool = True):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded and len(shp.adjustments) > 0:
        shp.adjustments[0] = 0.05
    shp.shadow.inherit = False
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border:
        shp.line.color.rgb = border
        shp.line.width = Pt(1.2)
    else:
        shp.line.fill.background()
    return shp


def _add_text(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    size: float = 14.0,
    bold: bool = False,
    color: RGBColor = TEXT,
    font: str = "Inter",
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color


def _style_light_slide(slide, eyebrow: str, title: str, footer_num: str, notes: str = "") -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG_LIGHT
    _add_text(slide, 0.67, 0.50, 11.8, 0.22, eyebrow, size=10.5, bold=True, color=TEAL, font="Inter")
    # Long headings shrink instead of wrapping into the cards below them.
    title_size = 27.0 if len(title) <= 52 else 23.0
    _add_text(slide, 0.67, 0.76, 12.0, 0.48, title, size=title_size, bold=True, color=NAVY, font="Plus Jakarta Sans")
    _add_text(slide, 0.67, 7.05, 9.5, 0.25, "GridBalance-IoT · COM473 Final Presentation", size=9.5, color=MUTED, font="Inter")
    _add_text(slide, 11.5, 7.05, 1.15, 0.25, footer_num, size=9.5, bold=True, color=MUTED, font="Inter", align=PP_ALIGN.RIGHT)
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def _move_slide(prs: Presentation, old_idx: int, new_idx: int) -> None:
    sld_id_lst = prs.slides._sldIdLst
    el = sld_id_lst[old_idx]
    sld_id_lst.remove(el)
    sld_id_lst.insert(new_idx, el)


def build_final_presentation(assets: dict[str, Path], ui_shots: dict[str, Path], out_pptx: Path) -> Path:
    from scripts.submission_stats import category_counts, run_summary
    from shared.config import APP_VERSION

    version = f"v{APP_VERSION}"
    total_tests, _ = category_counts()
    run = run_summary()
    passed_tests, skipped_tests = run["passed"], run["skipped"]
    prs = Presentation(str(PRE_PPTX))
    blank = prs.slide_layouts[6]

    # --- Upgrade existing Pre-Presentation Slides 1..8 ---
    # Slide 1 -> Hero Title
    s1 = prs.slides[0]
    s1.shapes.add_picture(str(assets["logo"]), Inches(0.75), Inches(1.25), width=Inches(0.72))
    _replace_text(s1.shapes[9], f"COM473 Final Defense · Release {version} (Dec 2026)")
    _replace_text(s1.shapes[12], "Autopilot • OCPP 2.0.1")
    s1.shapes[12].left = Inches(9.75)
    s1.shapes[12].width = Inches(2.65)
    s1.notes_slide.notes_text_frame.text = (
        f"Welcome the committee. Introduce GridBalance-IoT {version} — a closed-loop EV charging load balancer "
        f"with autonomous Autopilot (Auto-Thermal & Auto-BESS), {passed_tests} passing tests "
        f"({skipped_tests} environment-gated), and a 4-view live CPO console."
    )

    # Slide 2 -> Problem Statement
    s2 = prs.slides[1]
    _replace_text(s2.shapes[19], "≤ 99 A — Safe")
    _add_text(s2, 0.67, 6.28, 12.0, 0.35, "Even during a 156 A HVAC + 3-EV surge, closed-loop throttling maintains a strict ≤ 99.0 A safety envelope (0.0% exceedance).", size=12.5, bold=True, color=TEAL)
    s2.notes_slide.notes_text_frame.text = (
        "Explain the physical 100 A feeder limit: 45 A daytime load + three 32 A EVs = 141 A trip (156 A with HVAC). "
        "Static 10 A caps waste 60 A overnight; GridBalance-IoT keeps total load <= 99.0 A dynamically."
    )

    # Slide 3 -> Adaptive Allocation & Autopilot
    s3 = prs.slides[2]
    _add_rect(s3, 0.67, 5.85, 12.0, 0.72, WHITE, border=BORDER)
    _add_text(
        s3, 0.92, 6.04, 11.5, 0.36,
        "Closed-Loop Autopilot: Independent L1/L2/L3 phase budgets, IEC 6 A floor pausing, dynamic EV Plug/Base-Load reactivity, & Auto >65°C Thermal Guard.",
        size=12.0, bold=True, color=NAVY,
    )
    s3.notes_slide.notes_text_frame.text = (
        "Walk through Off-Peak (32 A), Daytime Peak (17 A), and HVAC Surge (13 A). "
        "Highlight Autopilot self-regulation: plugging/unplugging vehicles or changing building load recalculates EV capacity automatically."
    )

    # Slide 4 -> Production Scope + HIL
    s4 = prs.slides[3]
    _replace_text(s4.shapes[9], "03 • PRODUCTION SCOPE")
    _replace_text(s4.shapes[10], "Full-Stack Control + Hardware-in-the-Loop")
    _replace_text(s4.shapes[11], "Edge Simulators + Real Hardware")
    _replace_text(s4.shapes[12], "Async agents, Modbus TCP & ESP32 1 kHz PWM")
    _replace_text(s4.shapes[13], "MQTT v5, OCPP 2.0.1 & ISO 15118")
    _replace_text(s4.shapes[14], "2s Autopilot loop & Plug & Charge")
    _replace_text(s4.shapes[15], "4-View CPO Console & TimescaleDB")
    _replace_text(s4.shapes[16], f"{total_tests} collected CI tests & live GitHub Pages demo")
    for idx in (11, 12, 13, 14, 15, 16):
        s4.shapes[idx].width = Inches(4.25)
        s4.shapes[idx].text_frame.word_wrap = True
    s4.notes_slide.notes_text_frame.text = (
        "Show that GridBalance-IoT went far beyond simulation: real Modbus TCP meter parsing, ESP32 1 kHz PWM firmware, "
        "OCPP 1.6J/2.0.1 WebSocket, ISO 15118, TimescaleDB, and a 4-view live console."
    )

    # Slide 5 -> 4-Tier Architecture
    s5 = prs.slides[4]
    _replace_text(s5.shapes[14], "Autopilot: I_avail = max(0, I_eff(T_tx, V) − (I_base − I_solar − I_bess − I_v2g) − 1 A)  |  L1/L2/L3 & 6 A Floor")
    _replace_text(s5.shapes[16], "Edge & HIL Nodes")
    _replace_text(s5.shapes[17], "Simulators + Modbus TCP + ESP32")
    _replace_text(s5.shapes[22], "Control Core")
    _replace_text(s5.shapes[23], "FastAPI + Autopilot + OCPP 2.0.1")
    _replace_text(s5.shapes[25], "4-View CPO UI")
    _replace_text(s5.shapes[26], "Console + Prometheus + Grafana")
    s5.notes_slide.notes_text_frame.text = (
        "Walk left-to-right across the 4 decoupled tiers and explain the real-time closed-loop formula "
        "with thermal/voltage derating, DER offsets, and the 1.0 A safety margin."
    )

    # Slide 6 -> Broker Security & Fail-Safe
    prs.slides[5].notes_slide.notes_text_frame.text = (
        "Explain MQTT v5 TLS 1.3 transport encryption, per-device ACL command spoof blocking, "
        "and < 0.5 s Last Will and Testament (LWT) fail-safe capacity release."
    )

    # Slide 12 (originally index 6) -> 60-Second Stress Test & 100-EVSE Scale
    s_stress = prs.slides[6]
    _replace_text(s_stress.shapes[0], "12 • SIMULATION & SCALE PROOF")
    _add_text(s_stress, 0.67, 6.96, 12.0, 0.3, "Verified 0.015 ms avg loop latency (4-EVSE) and < 50 ms avg cycle across 100 mixed 1P/3P EVSEs (>40× faster than 2s SLA).", size=11.5, bold=True, color=TEAL)
    s_stress.notes_slide.notes_text_frame.text = (
        "Walk through the 4-stage 60s stress curve: Idle (45 A) -> 3 EVs plugged (141 A avoided) -> "
        "HVAC Surge (+15 A = 156 A avoided) -> 1 EV completes; zero trips and < 50 ms even at 100 EVSEs."
    )

    # Slide 13 (originally index 7) -> Final Validated Results
    s_final = prs.slides[7]
    s_final.shapes.add_picture(str(assets["logo"]), Inches(0.67), Inches(0.55), width=Inches(0.65))
    _replace_text(
        s_final.shapes[5],
        f"13 • VERIFIED FINAL RESULTS • {passed_tests} / {total_tests} AUTOMATED TESTS PASSING ({skipped_tests} GATED)",
    )
    _replace_text(s_final.shapes[7], "0.0%")
    _replace_text(s_final.shapes[8], "Breaker Exceedance (≤ 99 A)")
    _replace_text(s_final.shapes[9], "0.015 ms")
    _replace_text(s_final.shapes[10], "Control Latency (< 2s SLA)")
    _replace_text(s_final.shapes[11], "100.0%")
    _replace_text(s_final.shapes[12], "Off-Peak Utilization")
    _replace_text(s_final.shapes[13], "< 0.5 s")
    _replace_text(s_final.shapes[14], "Live MQTT LWT Recovery")
    _add_text(s_final, 0.94, 5.75, 11.45, 0.4, "Live Demo: https://coddiom.github.io/GridBalance/     |     Repo: https://github.com/CODDIOM/GridBalance", size=14, bold=True, color=TEAL_SOFT, font="Inter", align=PP_ALIGN.CENTER)
    _add_text(s_final, 0.94, 6.22, 11.45, 0.35, f"Berat Erol Çelik  •  Umut Odabaş  •  Elif Yaren Evin     |     {version}  •  Thank You — Questions?", size=12.5, color=RGBColor(203, 213, 225), font="Inter", align=PP_ALIGN.CENTER)
    s_final.notes_slide.notes_text_frame.text = (
        f"Conclude with the 4 verified KPIs, {passed_tests} passing of {total_tests} collected tests "
        f"({skipped_tests} are gated behind env flags), "
        "share the live GitHub Pages link, and invite jury questions."
    )

    # --- Add 6 New Slides (ordered into Slides 7, 8, 9, 10, 11, 12) ---
    # Slide 7 (index 8 before move): 06 • APPLICATION SECURITY & INTEGRITY
    sa = prs.slides.add_slide(blank)
    _style_light_slide(
        sa,
        "06 • APPLICATION SECURITY & INTEGRITY",
        "Zero-Trust RBAC, Rate Limiting & SHA-256 Audit Chain",
        "7 / 14",
        notes=(
            "Highlight defense-in-depth above MQTT: HS256 Bearer RBAC tokens (viewer/operator/admin), "
            "429 sliding-window rate limits, SHA-256 tamper-evident audit hash-chaining, and versioned SQL migrations."
        ),
    )
    sec_cards = [
        ("HS256 RBAC", "HS256 Stateless RBAC", "backend/auth.py issues signed Bearer tokens across 3 roles (viewer, operator, admin); /ws enforces ?token= validation with close code 1008.", TEAL),
        ("429 GUARD", "Sliding-Window Rate Limiter", "Per-IP burst guard (GRIDBALANCE_RATE_LIMIT_RPM) returns HTTP 429 Too Many Requests + Retry-After against telemetry/API floods.", BLUE),
        ("SHA-256", "Tamper-Evident Audit Chain", "audit_alerts chains prev_hash -> entry_hash per row with X-Operator attribution; /api/audit/verify flags any SQLite/PG tampering.", NAVY),
        ("MIGRATIONS", "Versioned Schema Migrations", "schema_migrations tracks 001_session_cost_tl, 002_audit_hash_chain, and 003_sites_registry across SQLite & TimescaleDB.", AMBER),
    ]
    for i, (badge, t, d, col) in enumerate(sec_cards):
        y = 1.60 + i * 1.32
        _add_rect(sa, 0.67, y, 12.0, 1.14, WHITE, border=BORDER)
        _add_rect(sa, 0.90, y + 0.19, 1.35, 0.30, col)
        _add_text(sa, 0.90, y + 0.22, 1.35, 0.26, badge, size=9.5, bold=True, color=WHITE, font="Inter", align=PP_ALIGN.CENTER)
        _add_text(sa, 2.40, y + 0.16, 10.0, 0.34, t, size=16.0, bold=True, color=NAVY, font="Plus Jakarta Sans")
        _add_text(sa, 0.90, y + 0.58, 11.5, 0.44, d, size=12.8, color=MUTED, font="Inter")

    # Slide 8 (index 9 before move): 07 • AUTOPILOT, DER & EPDK ToU
    sb = prs.slides.add_slide(blank)
    _style_light_slide(
        sb,
        "07 • AUTOPILOT, DER & TARIFF ENGINE",
        "Auto-Thermal, Auto-BESS, Solar PV, V2G & EPDK 3-Time ToU",
        "8 / 14",
        notes=(
            "Explain why thermal and DER controls run in closed-loop Autopilot instead of manual guesswork: "
            "transformer temperature heats/cools automatically from live load, BESS self-dispatches up to 20 A at congestion, "
            "and Turkey EPDK ToU + TEİAŞ emissions (0.42 kg CO2/kWh) track financial & carbon savings live."
        ),
    )
    der_cards = [
        ("AUTOPILOT GUARD", "Auto-Thermal & Phase Balance", "Transformer temp heats/cools physically from live Amps (throttling > 65°C), while Auto-Balance minimizes L1/L2/L3 phase skew.", TEAL),
        ("AUTO-BESS + PV", "Solar PV & Auto-BESS (≤ 20 A)", "Harvests midday Solar PV surplus and discharges stationary BESS up to 20 A automatically during evening peak surges.", BLUE),
        ("BIDIRECTIONAL V2G", "V2G + 5m/15m Forecaster", "Idle EVs export up to 16 A back to reduce net building load while rolling forecasting warns +5m / +15m congestion ahead.", NAVY),
    ]
    for i, (badge, t, d, col) in enumerate(der_cards):
        x = 0.67 + i * 4.09
        _add_rect(sb, x, 1.62, 3.82, 2.65, WHITE, border=BORDER)
        _add_rect(sb, x + 0.22, 1.82, 1.78, 0.28, col)
        _add_text(sb, x + 0.22, 1.84, 1.78, 0.24, badge, size=9.0, bold=True, color=WHITE, font="Inter", align=PP_ALIGN.CENTER)
        _add_text(sb, x + 0.22, 2.22, 3.38, 0.42, t, size=15.0, bold=True, color=NAVY, font="Plus Jakarta Sans")
        _add_text(sb, x + 0.22, 2.72, 3.38, 1.38, d, size=12.6, color=MUTED, font="Inter")

    _add_rect(sb, 0.67, 4.55, 12.0, 2.20, NAVY)
    _add_text(sb, 0.95, 4.74, 11.4, 0.34, "EPDK 3-TIME ToU & TEİAŞ EMISSIONS ENGINE", size=12.0, bold=True, color=TEAL_SOFT, font="Inter")
    for idx, (win, rate, note) in enumerate([
        ("Off-Peak (22:00–06:00)", "1.85 TL/kWh", "62.2% cheaper than peak; full 32 A fleet replenishment"),
        ("Standard (06:00–17:00)", "3.20 TL/kWh", "Aligned with rooftop Solar PV offset & campus daytime load"),
        ("Peak (17:00–22:00) + TEİAŞ", "4.90 TL/kWh", "Auto-BESS peak shaving + 0.42 kg CO₂/kWh avoided live"),
    ]):
        x = 0.95 + idx * 3.9
        _add_rect(sb, x, 5.20, 3.65, 1.30, RGBColor(30, 41, 59), border=TEAL)
        _add_text(sb, x + 0.16, 5.30, 3.3, 0.28, win, size=11.0, bold=True, color=WHITE, font="Inter")
        _add_text(sb, x + 0.16, 5.62, 3.3, 0.36, rate, size=17.0, bold=True, color=TEAL_SOFT, font="Plus Jakarta Sans")
        _add_text(sb, x + 0.16, 6.04, 3.3, 0.38, note, size=10.3, color=RGBColor(203, 213, 225), font="Inter")

    # Slide 9 (index 10 before move): 08 • FIELD EDGE & PROTOCOLS
    sc = prs.slides.add_slide(blank)
    _style_light_slide(
        sc,
        "08 • FIELD EDGE & PROTOCOLS",
        "Modbus TCP, ESP32 PWM, OCPP 2.0.1 & ISO 15118",
        "9 / 14",
        notes=(
            "Cover physical hardware readiness: Modbus TCP FC 0x04 smart meter adapter, ESP32 1 kHz PWM hardware code, "
            "dual-protocol OCPP 1.6J/2.0.1 WebSocket adapter, and ISO 15118 Plug & Charge certificates."
        ),
    )
    hw_quads = [
        ("MODBUS TCP", "Smart Meter Bridge", "edge_hw/modbus_meter.py reads 3-phase input registers (L1/L2/L3 A, V) via MBAP FC 0x04 and publishes MeterTelemetry to MQTT v5; verified against local TCP server.", TEAL),
        ("ESP32 HARDWARE", "1 kHz IEC 61851-1 PWM Firmware", "edge_hw/esp32_cp_pwm.ino (+ platformio.ini) outputs LEDC Control Pilot duty (I / 0.6) on GPIO 18 with MQTT LWT; verified via g++ C++17 syntax test.", BLUE),
        ("OCPP 1.6J / 2.0.1", "Dual WebSocket Charge Point Adapter", "/ocpp/{evse_id} negotiates both subprotocols: SetChargingProfile, BootNotification, SecurityEventNotification, TransactionEvent, Get/SetVariables, NotifyReport.", NAVY),
        ("ISO 15118", "Plug & Charge & Device Inspector", "Implements SignCertificate (SHA-256 CSR fingerprint), Get15118EVCertificate, and Authorize (eMAID contract) + interactive Device Model JSON inspector.", TEAL),
    ]
    for i, (badge, t, d, col) in enumerate(hw_quads):
        x = 0.67 + (i % 2) * 6.12
        y = 1.62 + (i // 2) * 2.58
        _add_rect(sc, x, y, 5.88, 2.34, WHITE, border=BORDER)
        _add_rect(sc, x + 0.24, y + 0.22, 1.52, 0.28, col)
        _add_text(sc, x + 0.24, y + 0.24, 1.52, 0.24, badge, size=9.0, bold=True, color=WHITE, font="Inter", align=PP_ALIGN.CENTER)
        _add_text(sc, x + 1.88, y + 0.20, 3.80, 0.36, t, size=14.5, bold=True, color=NAVY, font="Plus Jakarta Sans")
        _add_text(sc, x + 0.24, y + 0.68, 5.40, 1.45, d, size=12.6, color=MUTED, font="Inter")

    # Slide 10 (index 11 before move): 09 • REAL KAGGLE DATASETS & SCRUBBER
    sd = prs.slides.add_slide(blank)
    _style_light_slide(
        sd,
        "09 • REAL DATA & PROFILE REPLAY",
        "Ingested Kaggle Datasets & 24h Smart-Meter Replay",
        "10 / 14",
        notes=(
            "Show how validation uses real-world Kaggle datasets rather than synthetic guesses alone: "
            "UCI Electric Power (2.07M rows), Solar Power Plant 1, and Smart Home HomeC.csv (503k rows), plus custom CSV import."
        ),
    )
    _add_rect(sd, 0.67, 1.52, 7.65, 5.25, WHITE, border=BORDER)
    _add_text(sd, 0.90, 1.66, 7.20, 0.34, "24-Hour Aggregate Feeder & Solar PV Curves (Kaggle Replay)", size=14.5, bold=True, color=NAVY, font="Plus Jakarta Sans")
    sd.shapes.add_picture(str(assets["kaggle"]), Inches(0.84), Inches(2.08), width=Inches(7.30))
    _add_text(sd, 0.90, 5.15, 7.20, 1.45, "Replays authentic diurnal campus peaks (17:00–22:00 EPDK peak window shaded amber) alongside net building base load after midday Solar PV generation.", size=12.2, color=MUTED, font="Inter")

    kaggle_cards = [
        ("uciml/electric-power", "2.07M minute readings converted from kW household power into 400 V 3-phase feeder Amps.", TEAL),
        ("anikannal/solar-pv", "Plant_1 inverter AC generation curves providing realistic midday EV headroom expansion.", BLUE),
        ("taranvee/smart-home", "503k HomeC.csv residential load intervals modeling abrupt appliance & HVAC spikes.", NAVY),
        ("Custom CSV + 24h Scrubber", "Drag-and-drop CSV importer converts W/kW/MW to 3P Amps; Overview Scrubber steps 03:00–23:00 live.", TEAL),
    ]
    for i, (t, d, col) in enumerate(kaggle_cards):
        y = 1.52 + i * 1.34
        _add_rect(sd, 8.55, y, 4.12, 1.22, WHITE, border=BORDER)
        _add_rect(sd, 8.75, y + 0.16, 2.25, 0.28, col)
        _add_text(sd, 8.75, y + 0.18, 2.25, 0.24, t, size=9.5, bold=True, color=WHITE, font="Inter", align=PP_ALIGN.CENTER)
        _add_text(sd, 8.75, y + 0.52, 3.72, 0.62, d, size=11.0, color=MUTED, font="Inter")

    # Slide 11 (index 12 before move): 10 • 4-VIEW CPO OPERATOR CONSOLE
    se = prs.slides.add_slide(blank)
    _style_light_slide(
        se,
        f"10 • WEB OPERATOR CONSOLE ({version})",
        "4-View CPO Cockpit: Feeder, Chargers, Audit & AI Planner",
        "11 / 14",
        notes=(
            "Walk through our upgraded Nordic-Slate 4-view UI verified live on GitHub Pages (2560p, 1080p, 390px mobile): "
            "Overview (feeder gauge, clickable topology, 3 portal cards), Chargers & Control (EVSE DLM Cap badges, Plug/Unplug reactivity, dual charts), "
            "and Audit & Sessions (2-column cockpit, Savings & EVSE Power charts, SHA-256 log, OCPP Console, and COM473 SLA 100% PASS)."
        ),
    )
    views = [
        ("VIEW 1 · OVERVIEW COCKPIT", "Overview & Portal Cards", ui_shots["overview"], "• 100 A gauge + dynamic Base Load slider\n• Interactive Feeder -> Core -> EVSE topology\n• 3 bottom live mini-chart navigation portals", TEAL),
        ("VIEW 2 · CHARGERS & CONTROL", "4-Bay SCADA & DLM Caps", ui_shots["chargers"], "• Live EVSE-1..4 cards with DLM Cap badges & ETA\n• Instant Plug/Unplug EV capacity redistribution\n• Dual charts: EVSE vs. Cap & L1/L2/L3 Split", BLUE),
        ("VIEW 3 · AUDIT & SESSIONS", "2-Column Compliance Cockpit", ui_shots["audit"], "• 8 billing/CO₂/tariff tiles + seeded session ledger\n• Live Savings (TL/kWh) & EVSE Power Mix charts\n• SHA-256 feed, OCPP Console & SLA 100% PASS", NAVY),
    ]
    for i, (badge, t, shot, desc, col) in enumerate(views):
        x = 0.67 + i * 4.08
        _add_rect(se, x, 1.54, 3.84, 5.26, WHITE, border=BORDER)
        _add_rect(se, x + 0.18, 1.72, 2.35, 0.28, col)
        _add_text(se, x + 0.18, 1.74, 2.35, 0.24, badge, size=8.8, bold=True, color=WHITE, font="Inter", align=PP_ALIGN.CENTER)
        _add_text(se, x + 0.18, 2.06, 3.48, 0.34, t, size=14.0, bold=True, color=NAVY, font="Plus Jakarta Sans")
        _add_rect(se, x + 0.16, 2.44, 3.52, 2.04, BG_LIGHT, border=BORDER)
        # Fit by height so a 16:10 screenshot cannot spill over the bullets below it.
        pic = se.shapes.add_picture(str(shot), Inches(x + 0.19), Inches(2.50), height=Inches(1.92))
        pic.left = Inches(x + 0.19 + max(0.0, (3.46 - pic.width.inches) / 2))
        _add_text(se, x + 0.18, 4.62, 3.48, 2.05, desc, size=11.4, color=MUTED, font="Inter")

    # Slide 12: 11 • AI OPS AGENT - the chat panel, the guardrails and the learning loop.
    sf = prs.slides.add_slide(blank)
    _style_light_slide(
        sf,
        f"11 • AI OPS AGENT ({version})",
        "Agent Chat: Explainable, Guardrailed Autopilot",
        "12 / 14",
        notes=(
            "Open the agent panel and point out that it is a conversation, not a control board: the top rule "
            "arrives as a chat bubble with its confidence, evidence and Apply/Dismiss buttons, and a typed question "
            "gets an answer in the same thread. Then explain the three pillars on the left: 12 ranked rules, a "
            "single guardrailed executor (6-32 A per charger, <= 99 A feeder), and Autopilot with outcome-memory learning. "
            "Close with the fact that a 24-hour simulation held 0.0% feeder violations."
        ),
    )
    agent_cards = [
        (
            "12 RANKED RULES",
            "Explainable by construction",
            "Forecast, thermal drift, voltage, imbalance, SoC fleet, tariff and the 24 h plan feed confidence-scored advice with its evidence.",
            TEAL,
        ),
        (
            "ONE SAFE EXECUTOR",
            "Guardrails, not promises",
            "Every action passes one executor clamped to IEC 6-32 A per charger and 99 A on the feeder, and lands in the decision log.",
            BLUE,
        ),
        (
            "AUTOPILOT + LEARNING",
            "Applies, then measures",
            "Autopilot applies each safe action at most once per five minutes; the outcome memory moves rule confidence by at most ±5 points.",
            NAVY,
        ),
    ]
    for i, (badge, heading, desc, col) in enumerate(agent_cards):
        y = 1.52 + i * 1.58
        _add_rect(sf, 0.67, y, 5.62, 1.46, WHITE, border=BORDER)
        _add_rect(sf, 0.87, y + 0.14, 2.25, 0.28, col)
        _add_text(sf, 0.87, y + 0.16, 2.25, 0.24, badge, size=8.8, bold=True, color=WHITE, font="Inter", align=PP_ALIGN.CENTER)
        _add_text(sf, 0.87, y + 0.47, 5.2, 0.28, heading, size=13.0, bold=True, color=NAVY, font="Plus Jakarta Sans")
        _add_text(sf, 0.87, y + 0.76, 5.2, 0.62, desc, size=9.6, color=MUTED, font="Inter")

    _add_rect(sf, 6.55, 1.52, 6.1, 2.4, BG_LIGHT, border=BORDER)
    sf.shapes.add_picture(str(ui_shots["agent_chat"]), Inches(6.63), Inches(1.60), width=Inches(5.94))
    _add_text(
        sf,
        6.55,
        4.04,
        6.1,
        0.62,
        "Live panel: the top recommendation is a chat bubble with confidence, evidence and Apply / Dismiss; a typed question gets its answer in the same thread.",
        size=9.6,
        color=MUTED,
        font="Inter",
    )
    _add_text(
        sf,
        6.55,
        4.96,
        6.1,
        1.5,
        "• 0.0% feeder violations across a simulated 24 h day (4 chargers, 12 vehicles).\n"
        "• Autopilot and Shadow modes read the same rules; only the execution permission differs.\n"
        "• Near-miss trace and rule quality are exported to Prometheus and Grafana (panels 13-14).",
        size=10.6,
        color=MUTED,
        font="Inter",
    )

    # Reorder: [0..5, 6(stress), 7(final), 8(sa), 9(sb), 10(sc), 11(sd), 12(se), 13(sf)]
    # Move 8..13 before index 6 -> [0..5, sa, sb, sc, sd, se, sf, stress, final]
    for idx in (8, 9, 10, 11, 12, 13):
        _move_slide(prs, idx, idx - 2)

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))
    return out_pptx


def main() -> None:
    assets = generate_all_assets(ASSETS_DIR)
    pre = Presentation(str(PRE_PPTX))
    sec_img = ASSETS_DIR / "fig4_broker_acl.png"
    lwt_img = ASSETS_DIR / "fig5_lwt_failsafe.png"
    sec_img.write_bytes(pre.slides[5].shapes[2].image.blob)
    lwt_img.write_bytes(pre.slides[5].shapes[3].image.blob)
    assets["sec_acl"] = sec_img
    assets["lwt_failsafe"] = lwt_img
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = render_final_report_pdf(assets, UI_SHOTS, OUT_DIR / "GridBalance-IoT_Final_Report.pdf")
    pptx_path = build_final_presentation(assets, UI_SHOTS, OUT_DIR / "GridBalance-IoT_Final_Presentation.pptx")

    zip_path = OUT_DIR / "GridBalance-IoT_COM473_Submission.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(pdf_path, arcname=pdf_path.name)
        zf.write(pptx_path, arcname=pptx_path.name)

    # Keep the unzipped hand-in folder in sync with the ZIP contents.
    bundle_dir = OUT_DIR / "GridBalance-IoT_COM473_Submission"
    if bundle_dir.is_dir():
        for stale in bundle_dir.iterdir():
            if stale.name.startswith("~$"):
                stale.unlink(missing_ok=True)
    bundle_dir.mkdir(parents=True, exist_ok=True)
    for artefact in (pdf_path, pptx_path):
        shutil.copy2(artefact, bundle_dir / artefact.name)

    thumbs_dir = ASSETS_DIR / "slide_thumbs"
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    for stale in thumbs_dir.glob("slide-*.jpg"):
        stale.unlink(missing_ok=True)
    soffice_helper = ROOT / ".agents" / "skills" / "pptx" / "scripts" / "office" / "soffice.py"
    import subprocess
    subprocess.run(
        [sys.executable, str(soffice_helper), "--headless", "--convert-to", "pdf", str(pptx_path), "--outdir", str(thumbs_dir)],
        check=True,
        capture_output=True,
    )
    deck_pdf = thumbs_dir / f"{pptx_path.stem}.pdf"
    subprocess.run(["pdftoppm", "-jpeg", "-r", "110", str(deck_pdf), str(thumbs_dir / "slide")], check=True, capture_output=True)
    sunum_path = render_sunum_pdf(thumbs_dir, OUT_DIR / "sunum.pdf")

    print("PDF  :", pdf_path, f"({pdf_path.stat().st_size // 1024} KB)")
    print("PPTX :", pptx_path, f"({pptx_path.stat().st_size // 1024} KB)")
    print("ZIP  :", zip_path, f"({zip_path.stat().st_size // 1024} KB)")
    print("SUNUM:", sunum_path, f"({sunum_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
