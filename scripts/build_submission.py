"""Generate Final Report PDF, 12-slide 16:9 PowerPoint deck, and UBIS submission zip."""

from __future__ import annotations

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

from scripts.submission_assets import generate_all_assets
from scripts.submission_report_html import render_final_report_pdf

ASSETS_DIR = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/scratch/submission_assets")
UI_SHOT = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/browser_evidence/80cb6cff-0cec-4ff6-be7c-6b9e6520041d/final_step_6.png")
OUT_DIR = ROOT / "deliverables"

NAVY = RGBColor(15, 23, 42)
DARK_CARD = RGBColor(30, 41, 59)
BG_LIGHT = RGBColor(248, 250, 252)
WHITE = RGBColor(255, 255, 255)
BORDER = RGBColor(203, 213, 225)
TEXT = RGBColor(15, 23, 42)
MUTED = RGBColor(71, 85, 105)
TEAL = RGBColor(13, 148, 136)
TEAL_SOFT = RGBColor(94, 234, 212)
BLUE = RGBColor(2, 132, 199)
AMBER = RGBColor(234, 88, 12)
RED = RGBColor(220, 38, 38)


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(slide, x: float, y: float, w: float, h: float, fill: RGBColor, border: RGBColor | None = None, rounded: bool = True):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded and len(shp.adjustments) > 0:
        shp.adjustments[0] = 0.04
    shp.shadow.inherit = False
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border:
        shp.line.color.rgb = border
        shp.line.width = Pt(1.2)
    else:
        shp.line.fill.background()
    return shp


def _add_textbox(slide, x: float, y: float, w: float, h: float, text: str, size: int = 14, bold: bool = False, color: RGBColor = TEXT, align: PP_ALIGN = PP_ALIGN.LEFT, font: str = "Calibri") -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color


def _add_bullets(slide, x: float, y: float, w: float, h: float, items: list[tuple[str, str]], size: int = 14, color: RGBColor = TEXT) -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, (head, body) in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        r1 = p.add_run()
        r1.text = f"• {head}: " if head else "• "
        r1.font.name = "Calibri"
        r1.font.size = Pt(size)
        r1.font.bold = True
        r1.font.color.rgb = TEAL if color == TEXT else TEAL_SOFT
        r2 = p.add_run()
        r2.text = body
        r2.font.name = "Calibri"
        r2.font.size = Pt(size)
        r2.font.color.rgb = color


def _header(slide, num: int, tag: str, title: str, notes: str = "") -> None:
    _set_bg(slide, BG_LIGHT)
    _add_rect(slide, 0, 0, 13.333, 0.12, TEAL, rounded=False)
    _add_textbox(slide, 0.6, 0.28, 8.0, 0.3, tag.upper(), size=11, bold=True, color=TEAL)
    _add_textbox(slide, 0.6, 0.54, 11.6, 0.55, title, size=25, bold=True, color=NAVY)
    _add_rect(slide, 0.6, 1.15, 12.133, 0.025, BORDER, rounded=False)
    _add_textbox(slide, 0.6, 7.08, 9.5, 0.3, "GridBalance-IoT · COM473 Capstone Project · Istanbul Aydın University", size=10, color=MUTED)
    _add_textbox(slide, 11.5, 7.08, 1.2, 0.3, f"{num} / 12", size=10, bold=True, color=MUTED, align=PP_ALIGN.RIGHT)
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def build_presentation_pptx(assets: dict[str, Path], ui_shot: Path, out_pptx: Path) -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1 — Hero Title Slide
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, NAVY)
    _add_rect(s1, 0, 0, 0.25, 7.5, TEAL, rounded=False)
    s1.shapes.add_picture(str(assets["logo"]), Inches(0.8), Inches(0.75), width=Inches(1.05))
    _add_textbox(s1, 2.05, 0.85, 9.5, 0.38, "ISTANBUL AYDIN UNIVERSITY · COM473 CAPSTONE PROJECT", size=13, bold=True, color=TEAL_SOFT)
    _add_textbox(s1, 2.05, 1.18, 9.5, 0.35, "Department of Computer Engineering · Internet of Things & Industry 4.0", size=12, color=RGBColor(203, 213, 225))
    _add_textbox(s1, 0.8, 2.15, 11.7, 1.45, "GridBalance-IoT:\nSmart EV Charging Load Balancing System", size=38, bold=True, color=WHITE)
    _add_textbox(s1, 0.8, 3.85, 11.7, 0.6, "2-Second Closed-Loop Dynamic Load Balancer · MQTT v5 · OCPP 1.6J / 2.0.1 · ISO 15118 · IEC 61851-1", size=15, color=RGBColor(203, 213, 225))

    for idx, (val, lbl) in enumerate([("0.0%", "Breaker Exceedance"), ("0.015 ms", "Loop Latency"), ("100.0%", "Off-Peak Utilization"), ("150 / 150", "Tests & Green CI")]):
        x = 0.8 + idx * 3.0
        _add_rect(s1, x, 4.95, 2.8, 1.1, DARK_CARD, border=TEAL)
        _add_textbox(s1, x + 0.18, 5.05, 2.44, 0.48, val, size=24, bold=True, color=TEAL_SOFT)
        _add_textbox(s1, x + 0.18, 5.58, 2.44, 0.35, lbl, size=12, color=RGBColor(203, 213, 225))

    _add_textbox(s1, 0.8, 6.42, 11.8, 0.7, "Team: Berat Erol Çelik (Group Leader)  ·  Umut Odabaş  ·  Elif Yaren Evin     |     v3.35.0  ·  December 7, 2026", size=13, bold=True, color=WHITE)
    s1.notes_slide.notes_text_frame.text = "Introduce the team and explain that GridBalance-IoT stops 100 A main breaker trips without expensive transformer upgrades."

    # Slide 2 — Problem Statement
    s2 = prs.slides.add_slide(blank)
    _header(s2, 2, "Problem Statement", "Why Unmanaged EV Charging Trips Building Feeders", "Contrast 141A/156A unmanaged trip against 99A software-managed safety.")
    _add_rect(s2, 0.6, 1.45, 5.85, 4.15, WHITE, border=RED)
    _add_rect(s2, 0.6, 1.45, 5.85, 0.55, RED, rounded=False)
    _add_textbox(s2, 0.85, 1.54, 5.3, 0.4, "UNMANAGED CHARGING (NO LOAD BALANCER)", size=14, bold=True, color=WHITE)
    _add_textbox(s2, 0.85, 2.15, 5.3, 0.7, "141.0 A – 156.0 A", size=34, bold=True, color=RED)
    _add_bullets(s2, 0.85, 2.95, 5.35, 2.4, [
        ("EV Demand", "3 EVSEs × 32 A = 96.0 A simultaneous draw."),
        ("Daytime + HVAC", "45 A to 60 A base load -> 141 A / 156 A peak."),
        ("Consequence", "Instant 100 A main breaker trip & blackout."),
        ("Hardware Upgrade", "$30k–$80k transformer & utility wait time."),
    ], size=14)

    _add_rect(s2, 6.88, 1.45, 5.85, 4.15, WHITE, border=TEAL)
    _add_rect(s2, 6.88, 1.45, 5.85, 0.55, TEAL, rounded=False)
    _add_textbox(s2, 7.13, 1.54, 5.3, 0.4, "GRIDBALANCE-IOT CLOSED-LOOP CONTROL", size=14, bold=True, color=WHITE)
    _add_textbox(s2, 7.13, 2.15, 5.3, 0.7, "≤ 99.0 A (0% Exceedance)", size=34, bold=True, color=TEAL)
    _add_bullets(s2, 7.13, 2.95, 5.35, 2.4, [
        ("2s Cadence", "Real-time meter + EVSE feedback via MQTT v5."),
        ("Dynamic Throttling", "IEC 61851-1 Mode 3 pilot limits (6 A – 32 A)."),
        ("Zero Blackouts", "Hard 1.0 A safety margin protects 100 A breaker."),
        ("3× Capacity", "Triples chargers per building with zero rewiring."),
    ], size=14)

    _add_rect(s2, 0.6, 5.85, 12.13, 0.95, NAVY)
    _add_textbox(s2, 0.85, 6.08, 11.6, 0.55, "Key Insight: Real-time software orchestration + DER (Solar PV / BESS / V2G) eliminates hardware bottlenecks immediately.", size=15, bold=True, color=TEAL_SOFT, align=PP_ALIGN.CENTER)

    # Slide 3 — Objectives & KPIs
    s3 = prs.slides.add_slide(blank)
    _header(s3, 3, "Engineering Objectives", "Proposal Targets vs. Measured Performance", "All four core engineering KPIs exceed proposal targets.")
    kpis = [
        ("0.0%", "Feeder Limit Exceedance", "Target: 0% (<= 99.0 A)", "Strict 1.0 A safety margin enforced across all 3 phases.", TEAL),
        ("0.015 ms", "Throttle Loop Latency", "Target: < 2,000 ms", "0.015 ms 4-EVSE loop; < 50 ms even at 100 EVSE scale.", BLUE),
        ("100.0%", "Off-Peak Utilization", "Target: > 90% spare use", "Full 64 A / 64 A spare night budget allocated cleanly.", TEAL),
        ("< 0.5 s", "Offline LWT Recovery", "Target: < 6.0 s recovery", "Mosquitto MQTT v5 LWT releases 32 A reservations fast.", BLUE),
    ]
    for i, (val, title, tgt, desc, col) in enumerate(kpis):
        x = 0.6 + i * 3.1
        _add_rect(s3, x, 1.55, 2.88, 3.65, WHITE, border=col)
        _add_rect(s3, x, 1.55, 2.88, 0.14, col, rounded=False)
        _add_textbox(s3, x + 0.2, 1.85, 2.48, 0.7, val, size=34, bold=True, color=col)
        _add_textbox(s3, x + 0.2, 2.62, 2.48, 0.5, title, size=15, bold=True, color=NAVY)
        _add_textbox(s3, x + 0.2, 3.12, 2.48, 0.35, tgt, size=12, bold=True, color=TEAL)
        _add_textbox(s3, x + 0.2, 3.58, 2.48, 1.35, desc, size=13, color=MUTED)
    _add_rect(s3, 0.6, 5.45, 12.13, 1.25, WHITE, border=BORDER)
    _add_bullets(s3, 0.85, 5.62, 11.6, 0.95, [
        ("Quality Gate", "150 / 150 automated pytest cases + Ruff + Mypy (29 source files) + Docker Mosquitto ACL E2E + Chromium Playwright CI."),
        ("Code Modularity", "Single-responsibility architecture strictly <= 486 lines per module across backend/, frontend/, and simulators/."),
    ], size=13)

    # Slide 4 — 4-Tier Architecture
    s4 = prs.slides.add_slide(blank)
    _header(s4, 4, "System Architecture", "4-Tier Decoupled Closed-Loop Architecture", "Walk through Edge -> MQTT Broker -> FastAPI Control Core -> Web Console.")
    s4.shapes.add_picture(str(assets["arch"]), Inches(0.65), Inches(1.38), width=Inches(12.0))
    _add_rect(s4, 0.65, 5.98, 12.0, 0.9, WHITE, border=TEAL)
    _add_textbox(s4, 0.9, 6.18, 11.5, 0.5, "Swappable Edge: Virtual asyncio simulators (simulators/) and real field adapters (edge_hw/modbus_meter.py + esp32_cp_pwm.ino) share identical MQTT v5 schemas.", size=13.5, bold=True, color=NAVY)

    # Slide 5 — Load Balancing Math
    s5 = prs.slides.add_slide(blank)
    _header(s5, 5, "Control Algorithms", "Phase-Aware Water-Filling & IEC 61851-1 Math", "Explain L1/L2/L3 protection, thermal/sag derating, and 6 A floor pausing.")
    _add_rect(s5, 0.6, 1.45, 6.1, 5.3, NAVY, border=TEAL)
    _add_textbox(s5, 0.85, 1.65, 5.6, 0.4, "CORE FEEDER & WATER-FILLING EQUATIONS", size=13, bold=True, color=TEAL_SOFT)
    eqs = (
        "1. Thermal & Voltage-Sag Derating:\n"
        "   I_therm = max(60, I_nom - max(0, T_tx - 65°C))\n"
        "   I_eff   = I_therm * (V / 400V)  if V < 380V\n\n"
        "2. Net Base Load & Available EV Headroom:\n"
        "   I_net   = max(0, I_base - I_solar - I_bess - I_v2g)\n"
        "   I_avail = max(0, I_eff - I_net - 1 A) -> <= 99 A\n\n"
        "3. Per-Phase Constraint (p in {L1, L2, L3}):\n"
        "   Sum_{i in A_p} I_i <= I_avail\n"
        "   I_i in {0 A} U [6.0 A, 32.0 A]\n\n"
        "4. IEC 61851-1 1 kHz PWM Duty Cycle:\n"
        "   Duty(%) = I_alloc / 0.6   (6A->10%, 32A->53.3%)"
    )
    _add_textbox(s5, 0.85, 2.15, 5.65, 4.35, eqs, size=11.5, color=WHITE, font="Consolas")

    cards5 = [
        ("6 A Floor Protection", "If sharing drops per-EV current below 6 A, highest-SoC EVs pause safely so others keep charging."),
        ("Phase-Aware Balancing", "Independent L1/L2/L3 budgets allow three 1-phase EVs to pull 32 A each without tripping phase breakers."),
        ("SoC-Priority + Urgency", "Weights spare current by (105 - SoC) * priority * departure_urgency so depleted/departing cars finish on time."),
        ("CC/CV BMS Taper Reclaim", "Detects battery taper > 80% SoC and immediately redistributes unused current headroom to queued EVSEs."),
    ]
    for idx, (t, d) in enumerate(cards5):
        y = 1.45 + idx * 1.36
        _add_rect(s5, 6.95, y, 5.78, 1.2, WHITE, border=BORDER)
        _add_textbox(s5, 7.2, y + 0.12, 5.3, 0.35, t, size=14, bold=True, color=TEAL)
        _add_textbox(s5, 7.2, y + 0.48, 5.3, 0.62, d, size=12.5, color=MUTED)

    # Slide 6 — DER, V2G & EPDK Tariffs
    s6 = prs.slides.add_slide(blank)
    _header(s6, 6, "Energy & Economics", "Solar PV, BESS, Bidirectional V2G & EPDK ToU", "Show how renewable offsets and Turkish EPDK tariffs optimize cost and CO2.")
    cards6 = [
        ("Solar PV Offset + Forecast", "Subtracks live solar generation (24h forecast) before EV headroom allocation; captures excess daytime PV."),
        ("Auto-BESS Peak Shaving", "Charges stationary battery during excess solar / off-peak; discharges up to 20 A during peak congestion."),
        ("Bidirectional V2G (<= 16 A)", "Selected EVs feed back into building base load while safely excluded from simultaneous charging allocation."),
    ]
    for idx, (t, d) in enumerate(cards6):
        x = 0.6 + idx * 4.1
        _add_rect(s6, x, 1.45, 3.88, 2.1, WHITE, border=TEAL)
        _add_textbox(s6, x + 0.2, 1.62, 3.48, 0.4, t, size=15, bold=True, color=NAVY)
        _add_textbox(s6, x + 0.2, 2.1, 3.48, 1.3, d, size=13, color=MUTED)

    _add_rect(s6, 0.6, 3.85, 12.13, 2.95, WHITE, border=BLUE)
    _add_textbox(s6, 0.85, 4.0, 11.5, 0.4, "REPUBLIC OF TURKEY EPDK 3-TIME ToU TARIFF & TEİAŞ CARBON METRICS", size=13, bold=True, color=BLUE)
    _add_bullets(s6, 0.85, 4.48, 11.5, 2.1, [
        ("Off-Peak Window (22:00–06:00)", "1.85 TL/kWh — Ideal for maximum 32 A fleet replenishment (62.2% cheaper than peak)."),
        ("Standard Window (06:00–17:00)", "3.20 TL/kWh — Paired with midday Solar PV offset (peaks at 11:00–13:00)."),
        ("Peak Window (17:00–22:00)", "4.90 TL/kWh + Dynamic Spot Override — Auto-BESS & V2G shave peak utility costs."),
        ("TEİAŞ Grid CO₂ Factor", "0.42 kg CO₂/kWh live avoided emissions & 30-day projected TL savings tracked per session."),
    ], size=13.5)

    # Slide 7 — Industrial Protocols & Hardware
    s7 = prs.slides.add_slide(blank)
    _header(s7, 7, "Hardware & Protocols", "Industrial Edge Drivers & OCPP 1.6J / 2.0.1 / ISO 15118", "Highlight real hardware bridges ready for field deployment.")
    quads = [
        ("Modbus TCP Smart Meter (FC 0x04)", "edge_hw/modbus_meter.py polls Eastron SDM630 / SunSpec 3-phase input registers (L1/L2/L3 A, V) over MBAP TCP and publishes MeterTelemetry to MQTT v5.", TEAL),
        ("ESP32 IEC 61851-1 1 kHz PWM", "edge_hw/esp32_cp_pwm.ino (+ platformio.ini) drives GPIO 18 1 kHz LEDC PWM (duty = I / 0.6) with MQTT LWT; verified via g++ C++17 syntax test.", BLUE),
        ("OCPP 1.6J & 2.0.1 WebSocket", "/ocpp/{evse_id} negotiates both subprotocols: SetChargingProfile, BootNotification, SecurityEventNotification, TransactionEvent, Get/SetVariables, NotifyReport.", NAVY),
        ("ISO 15118 Plug & Charge Ready", "Handles SignCertificate (SHA-256 CSR fingerprint), Get15118EVCertificate, and Authorize (eMAID contract token) + interactive Device Model JSON inspector.", TEAL),
    ]
    for idx, (t, d, col) in enumerate(quads):
        x = 0.6 + (idx % 2) * 6.2
        y = 1.45 + (idx // 2) * 2.68
        _add_rect(s7, x, y, 5.93, 2.42, WHITE, border=col)
        _add_rect(s7, x, y, 0.14, 2.42, col, rounded=False)
        _add_textbox(s7, x + 0.35, y + 0.25, 5.3, 0.45, t, size=16, bold=True, color=col)
        _add_textbox(s7, x + 0.35, y + 0.82, 5.3, 1.4, d, size=13.5, color=MUTED)

    # Slide 8 — Security & Integrity
    s8 = prs.slides.add_slide(blank)
    _header(s8, 8, "Cybersecurity & Auditability", "Defense-in-Depth Security Architecture", "Cover MQTT ACL spoofing defense, HS256 RBAC, rate limit, and SHA-256 audit chain.")
    layers = [
        ("1. MQTT v5 Per-Device ACL & TLS 1.3", "EVSE clients can publish only telemetry/status and subscribe read-only to commands — spoofed current-limit injections are blocked by Mosquitto broker.", TEAL),
        ("2. Stateless HS256 RBAC & WS Token Guard", "backend/auth.py issues HS256 Bearer tokens across 3 roles (viewer, operator, admin); /ws enforces ?token= validation with close code 1008.", BLUE),
        ("3. Sliding-Window Write Rate Limiter", "Per-IP rate guard (GRIDBALANCE_RATE_LIMIT_RPM) returns HTTP 429 + Retry-After against API flooding or runaway scripts.", AMBER),
        ("4. SHA-256 Tamper-Evident Audit Chain", "SQLite/PostgreSQL audit_alerts chain every record's SHA-256 digest (prev_hash -> entry_hash) with X-Operator attribution & /api/audit/verify.", NAVY),
    ]
    for idx, (t, d, col) in enumerate(layers):
        y = 1.45 + idx * 1.34
        _add_rect(s8, 0.6, y, 12.13, 1.15, WHITE, border=col)
        _add_rect(s8, 0.6, y, 0.18, 1.15, col, rounded=False)
        _add_textbox(s8, 0.95, y + 0.12, 11.5, 0.38, t, size=15, bold=True, color=col)
        _add_textbox(s8, 0.95, y + 0.52, 11.5, 0.55, d, size=13, color=MUTED)

    # Slide 9 — Real Kaggle Datasets
    s9 = prs.slides.add_slide(blank)
    _header(s9, 9, "Real-World Datasets", "Ingested Kaggle Smart-Meter & Solar PV Profiles", "Present real datasets downloaded via kagglehub and ingested via scripts/ingest_kaggle_datasets.py.")
    s9.shapes.add_picture(str(assets["kaggle"]), Inches(1.4), Inches(1.34), width=Inches(10.55))
    ds_cards = [
        ("UCI Electric Power (uciml)", "2.07M minute readings (household_power_consumption.txt) scaled to 400 V 3P feeder."),
        ("Solar Plant 1 (anikannal)", "Real inverter AC_POWER diurnal solar curve offsetting midday building base load."),
        ("Smart Home HomeC (taranvee)", "503k smart-home intervals + custom CSV Upload converter (kW / W / MW -> A)."),
    ]
    for idx, (t, d) in enumerate(ds_cards):
        x = 0.6 + idx * 4.1
        _add_rect(s9, x, 5.68, 3.9, 1.18, WHITE, border=BORDER)
        _add_textbox(s9, x + 0.16, 5.76, 3.58, 0.32, t, size=12.5, bold=True, color=TEAL)
        _add_textbox(s9, x + 0.16, 6.1, 3.58, 0.66, d, size=11.5, color=MUTED)

    # Slide 10 — 60s Stress Test & Scale
    s10 = prs.slides.add_slide(blank)
    _header(s10, 10, "Experimental Validation", "60-Second Stress Test & 100-EVSE Scale SLA", "Demonstrate 0.0% exceedance through 141A and 156A surge transitions.")
    s10.shapes.add_picture(str(assets["stress"]), Inches(0.6), Inches(1.4), width=Inches(7.7))
    _add_rect(s10, 8.55, 1.4, 4.18, 5.3, WHITE, border=NAVY)
    _add_textbox(s10, 8.78, 1.58, 3.7, 0.4, "BENCHMARK SUMMARY", size=14, bold=True, color=NAVY)
    _add_bullets(s10, 8.75, 2.05, 3.8, 4.4, [
        ("0–8s Idle", "45 A base -> 45 A total."),
        ("10–28s 3 EVs", "141 A trip prevented -> 99.0 A safe (18.0 A / EV)."),
        ("30–44s HVAC Surge", "156 A fault prevented -> 99.0 A safe (13.0 A / EV)."),
        ("46–58s 1 EV Full", "124 A overload prevented -> 99.0 A safe (19.5 A / EV)."),
        ("100-EVSE Scale", "50 cycles verified < 50 ms/cycle avg (>40x faster than 2s SLA)."),
    ], size=12.5)

    # Slide 11 — Live Console Showcase
    s11 = prs.slides.add_slide(blank)
    _header(s11, 11, "Operator Console & Deployment", "Clean 3-View Web Console & Zero-Install GitHub Pages", "Showcase live verified screenshot (1920x1080 & 390x844 responsive, 0 console errors).")
    s11.shapes.add_picture(str(ui_shot), Inches(0.6), Inches(1.45), width=Inches(8.15))
    _add_rect(s11, 8.95, 1.45, 3.78, 4.58, WHITE, border=TEAL)
    _add_textbox(s11, 9.18, 1.62, 3.3, 0.4, "CONSOLE HIGHLIGHTS", size=14, bold=True, color=TEAL)
    _add_bullets(s11, 9.15, 2.08, 3.35, 3.8, [
        ("Clean Executive UX", "Radial 100 A gauge, L1/L2/L3 live bars, 1-click Autopilot."),
        ("Multi-Site & RBAC", "Header substation selector + themed HS256 login dialog."),
        ("Interactive Tools", "24h Scrubber, 60s Stress Test, OCPP Inspector & Copy JSON."),
        ("Responsive Parity", "Zero overflow at 1920x1080 & 390x844 mobile (Playwright verified)."),
    ], size=12.5)

    # Slide 12 — Conclusion & Q&A
    s12 = prs.slides.add_slide(blank)
    _set_bg(s12, NAVY)
    _add_rect(s12, 0, 0, 13.333, 0.14, TEAL, rounded=False)
    s12.shapes.add_picture(str(assets["logo"]), Inches(0.8), Inches(0.65), width=Inches(0.85))
    _add_textbox(s12, 1.85, 0.72, 10.5, 0.65, "Conclusion & Live Demonstration", size=30, bold=True, color=WHITE)
    _add_bullets(s12, 0.85, 1.75, 11.6, 3.1, [
        ("Safe EV Scale", "Zero breaker trips (<= 99.0 A) across 141 A / 156 A load surges while maximizing off-peak utilization (100.0%)."),
        ("Production-Ready Engineering", "150/150 pytest, Ruff, Mypy, Docker Mosquitto ACL E2E, Chromium Playwright CI, and GitHub Pages Green."),
        ("Zero-Install Live Demo", "https://coddiom.github.io/GridBalance/   |   Source: https://github.com/CODDIOM/GridBalance"),
        ("Local & Container Deploy", "uv run python scripts/run_demo.py   or   docker compose up --build (FastAPI + Mosquitto + TimescaleDB + Grafana)"),
    ], size=15, color=RGBColor(226, 232, 240))
    _add_rect(s12, 0.85, 5.2, 11.6, 1.35, DARK_CARD, border=TEAL)
    _add_textbox(s12, 1.1, 5.42, 11.1, 0.45, "Thank You — Questions & Live Demo", size=22, bold=True, color=TEAL_SOFT, align=PP_ALIGN.CENTER)
    _add_textbox(s12, 1.1, 5.95, 11.1, 0.4, "Berat Erol Çelik  ·  Umut Odabaş  ·  Elif Yaren Evin     |     Istanbul Aydın University · COM473", size=13, color=RGBColor(203, 213, 225), align=PP_ALIGN.CENTER)
    s12.notes_slide.notes_text_frame.text = "Invite jury questions and open https://coddiom.github.io/GridBalance/ for live interactive demo."

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))
    return out_pptx


def main() -> None:
    assets = generate_all_assets(ASSETS_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = render_final_report_pdf(assets, UI_SHOT, OUT_DIR / "GridBalance-IoT_Final_Report.pdf")
    pptx_path = build_presentation_pptx(assets, UI_SHOT, OUT_DIR / "GridBalance-IoT_Final_Presentation.pptx")

    zip_path = OUT_DIR / "GridBalance-IoT_COM473_Submission.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(pdf_path, arcname=pdf_path.name)
        zf.write(pptx_path, arcname=pptx_path.name)

    print("PDF :", pdf_path, f"({pdf_path.stat().st_size // 1024} KB)")
    print("PPTX:", pptx_path, f"({pptx_path.stat().st_size // 1024} KB)")
    print("ZIP :", zip_path, f"({zip_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
