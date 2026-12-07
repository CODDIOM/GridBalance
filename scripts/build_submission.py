"""Evolve the COM473 Pre-Presentation PPTX into the 12-slide Final Presentation + PDF + ZIP."""

from __future__ import annotations

import copy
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

PRE_PPTX = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/.user_uploaded/media_1796661573008_775492db.pptx")
ASSETS_DIR = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/scratch/submission_assets")
UI_SHOT = Path("/home/berat-erol-celik/.gemini/antigravity/brain/f2a2a568-1f5b-4e58-9af7-495a4ab8fe83/browser_evidence/80cb6cff-0cec-4ff6-be7c-6b9e6520041d/final_step_6.png")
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
    _add_text(slide, 0.67, 0.76, 12.0, 0.48, title, size=27.0, bold=True, color=NAVY, font="Plus Jakarta Sans")
    _add_text(slide, 0.67, 7.05, 9.5, 0.25, "GridBalance-IoT · COM473 Final Presentation", size=9.5, color=MUTED, font="Inter")
    _add_text(slide, 11.5, 7.05, 1.15, 0.25, footer_num, size=9.5, bold=True, color=MUTED, font="Inter", align=PP_ALIGN.RIGHT)
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def _move_slide(prs: Presentation, old_idx: int, new_idx: int) -> None:
    sld_id_lst = prs.slides._sldIdLst
    el = sld_id_lst[old_idx]
    sld_id_lst.remove(el)
    sld_id_lst.insert(new_idx, el)


def build_final_presentation(assets: dict[str, Path], ui_shot: Path, out_pptx: Path) -> Path:
    prs = Presentation(str(PRE_PPTX))
    blank = prs.slide_layouts[6]

    # --- Upgrade existing Pre-Presentation Slides 1..8 ---
    # Original Slide 1 -> Hero Title (keep dark bg + EV car card, add GridBalance logo + Final metadata)
    s1 = prs.slides[0]
    s1.shapes.add_picture(str(assets["logo"]), Inches(0.75), Inches(1.25), width=Inches(0.72))
    _replace_text(s1.shapes[9], "COM473 Final Defense · Release v3.35.0 (Dec 2026)")
    _replace_text(s1.shapes[12], "OCPP 2.0.1 • ISO 15118")
    s1.shapes[12].left = Inches(9.95)
    s1.shapes[12].width = Inches(2.45)
    s1.notes_slide.notes_text_frame.text = "Evolved from pre-presentation: full production implementation with 150 passing tests, real Kaggle datasets, hardware drivers, and live web console."

    # Original Slide 2 -> Problem Statement (preserve look, update measured protection & HVAC surge note)
    s2 = prs.slides[1]
    _replace_text(s2.shapes[19], "≤ 99 A — Safe")
    _add_text(s2, 0.67, 6.28, 12.0, 0.35, "Even during a 156 A HVAC + 3-EV surge, closed-loop throttling maintains a strict ≤ 99.0 A safety envelope (0.0% exceedance).", size=12.5, bold=True, color=TEAL)

    # Original Slide 3 -> Adaptive Allocation (preserve 3 cards + add Phase-Aware / Thermal note)
    s3 = prs.slides[2]
    _add_rect(s3, 0.67, 5.85, 12.0, 0.72, WHITE, border=BORDER)
    _add_text(s3, 0.92, 6.06, 11.5, 0.35, "Upgraded Beyond Equal Split: Independent L1/L2/L3 phase budgets, IEC 6 A floor pausing, SoC + Departure Urgency, & > 65°C Thermal Derating.", size=12.5, bold=True, color=NAVY)

    # Original Slide 4 -> Scope upgraded from "100% Software" -> "Virtual Edge + Hardware-in-the-Loop"
    s4 = prs.slides[3]
    _replace_text(s4.shapes[9], "03 • PRODUCTION SCOPE")
    _replace_text(s4.shapes[10], "Full-Stack Control + Hardware-in-the-Loop")
    _replace_text(s4.shapes[11], "Edge Simulators + Real Hardware")
    _replace_text(s4.shapes[12], "Async agents, Modbus TCP & ESP32 1 kHz PWM")
    _replace_text(s4.shapes[13], "MQTT v5, OCPP 2.0.1 & ISO 15118")
    _replace_text(s4.shapes[14], "2s closed-loop control & Plug & Charge")
    _replace_text(s4.shapes[15], "Live Web Console & TimescaleDB")
    _replace_text(s4.shapes[16], "150 CI tests & live GitHub Pages demo")
    for idx in (11, 12, 13, 14, 15, 16):
        s4.shapes[idx].width = Inches(4.25)
        s4.shapes[idx].text_frame.word_wrap = True

    # Original Slide 5 -> 4-Tier Architecture (update descriptions & enhanced formula)
    s5 = prs.slides[4]
    _replace_text(s5.shapes[14], "Formula: I_avail = max(0, I_eff(T_tx, V) − (I_base − I_solar − I_bess − I_v2g) − 1 A)  |  L1/L2/L3 & 6 A Floor")
    _replace_text(s5.shapes[16], "Edge & HIL Nodes")
    _replace_text(s5.shapes[17], "Simulators + Modbus TCP + ESP32")
    _replace_text(s5.shapes[22], "Control Core")
    _replace_text(s5.shapes[23], "FastAPI + OCPP 2.0.1 + RBAC")
    _replace_text(s5.shapes[25], "Web UI & Monitoring")
    _replace_text(s5.shapes[26], "Console + Prometheus + Grafana")

    # Original Slide 6 -> Broker Security & Fail-Safe (kept intact — it's gorgeous!)
    # Original Slide 7 -> 60-Second Stress Test (update eyebrow -> 10 • SIMULATION PROOF & add 100-EVSE note)
    s_stress = prs.slides[6]
    _replace_text(s_stress.shapes[0], "10 • SIMULATION & SCALE PROOF")
    _add_text(s_stress, 0.67, 6.96, 12.0, 0.3, "Verified 0.015 ms avg loop latency (4-EVSE) and < 50 ms avg cycle across 100 mixed 1P/3P EVSEs (>40× faster than 2s SLA).", size=11.5, bold=True, color=TEAL)

    # Original Slide 8 -> Final Validated Results (dark hero targets -> MEASURED ACHIEVEMENTS!)
    s_final = prs.slides[7]
    s_final.shapes.add_picture(str(assets["logo"]), Inches(0.67), Inches(0.55), width=Inches(0.65))
    _replace_text(s_final.shapes[5], "11 • VERIFIED FINAL RESULTS • 150 / 150 AUTOMATED TESTS PASSING")
    _replace_text(s_final.shapes[7], "0.0%")
    _replace_text(s_final.shapes[8], "Breaker Exceedance (≤ 99 A)")
    _replace_text(s_final.shapes[9], "0.015 ms")
    _replace_text(s_final.shapes[10], "Control Latency (< 2s SLA)")
    _replace_text(s_final.shapes[11], "100.0%")
    _replace_text(s_final.shapes[12], "Off-Peak Utilization")
    _replace_text(s_final.shapes[13], "< 0.5 s")
    _replace_text(s_final.shapes[14], "Live MQTT LWT Recovery")
    _add_text(s_final, 0.94, 5.75, 11.45, 0.4, "Live Demo: https://coddiom.github.io/GridBalance/     |     Repo: https://github.com/CODDIOM/GridBalance", size=14, bold=True, color=TEAL_SOFT, font="Inter", align=PP_ALIGN.CENTER)
    _add_text(s_final, 0.94, 6.22, 11.45, 0.35, "Berat Erol Çelik  •  Umut Odabaş  •  Elif Yaren Evin     |     v3.35.0  •  Thank You — Questions?", size=12.5, color=RGBColor(203, 213, 225), font="Inter", align=PP_ALIGN.CENTER)

    # --- Add 4 New Slides Matching Exact Pre-Presentation Aesthetic ---
    # New Slide A (will be Slide 7): 06 • APPLICATION SECURITY & AUDITABILITY
    sa = prs.slides.add_slide(blank)
    _style_light_slide(sa, "06 • APPLICATION SECURITY & INTEGRITY", "Zero-Trust RBAC, Rate Limiting & SHA-256 Audit Chain", "7 / 12")
    sec_cards = [
        ("HS256 Stateless RBAC", "backend/auth.py issues signed Bearer tokens across 3 roles (viewer, operator, admin); /ws enforces ?token= validation with close code 1008.", TEAL),
        ("Sliding-Window Rate Limiter", "Per-IP burst guard (GRIDBALANCE_RATE_LIMIT_RPM) returns HTTP 429 Too Many Requests + Retry-After against floods.", BLUE),
        ("SHA-256 Audit Hash-Chain", "audit_alerts chains prev_hash -> entry_hash per row with X-Operator attribution; /api/audit/verify flags any SQLite/PG tampering.", NAVY),
        ("Versioned Schema Migrations", "schema_migrations tracks 001_session_cost_tl, 002_audit_hash_chain, and 003_sites_registry across SQLite & TimescaleDB.", AMBER),
    ]
    for i, (t, d, col) in enumerate(sec_cards):
        y = 1.65 + i * 1.3
        _add_rect(sa, 0.67, y, 12.0, 1.12, WHITE, border=BORDER)
        _add_rect(sa, 0.67, y, 0.14, 1.12, col, rounded=False)
        _add_text(sa, 1.0, y + 0.14, 11.4, 0.34, t, size=16.0, bold=True, color=col, font="Plus Jakarta Sans")
        _add_text(sa, 1.0, y + 0.52, 11.4, 0.48, d, size=13.0, color=MUTED, font="Inter")

    # New Slide B (will be Slide 8): 07 • DER, V2G & EPDK ToU OPTIMIZATION
    sb = prs.slides.add_slide(blank)
    _style_light_slide(sb, "07 • ENERGY & TARIFF OPTIMIZATION", "Solar PV, Auto-BESS, V2G & Turkey EPDK 3-Time ToU", "8 / 12")
    der_cards = [
        ("Solar PV + 24h Forecast", "Offsets daytime building load using live PV curves; rolling congestion forecaster predicts +5m / +15m feeder peaks.", TEAL),
        ("Auto-BESS Peak Shaving", "Stores midday solar surplus and dispatches up to 20 A discharge automatically during evening feeder congestion.", BLUE),
        ("Bidirectional V2G (≤ 16 A)", "Idle EVs can feed energy back to reduce net building load while cleanly excluded from concurrent charge budgets.", NAVY),
    ]
    for i, (t, d, col) in enumerate(der_cards):
        x = 0.67 + i * 4.09
        _add_rect(sb, x, 1.7, 3.82, 2.55, WHITE, border=BORDER)
        _add_rect(sb, x, 1.7, 3.82, 0.1, col, rounded=False)
        _add_text(sb, x + 0.24, 1.98, 3.34, 0.42, t, size=16.0, bold=True, color=NAVY, font="Plus Jakarta Sans")
        _add_text(sb, x + 0.24, 2.52, 3.34, 1.45, d, size=13.0, color=MUTED, font="Inter")

    _add_rect(sb, 0.67, 4.58, 12.0, 2.15, NAVY)
    _add_text(sb, 0.95, 4.78, 11.4, 0.35, "EPDK 3-TIME ToU & TEİAŞ EMISSIONS ENGINE", size=12.5, bold=True, color=TEAL_SOFT, font="Inter")
    for idx, (win, rate, note) in enumerate([
        ("Off-Peak (22:00–06:00)", "1.85 TL/kWh", "62.2% cheaper than peak; full 32 A fleet replenishment"),
        ("Standard (06:00–17:00)", "3.20 TL/kWh", "Coincides with Solar PV generation & campus office load"),
        ("Peak (17:00–22:00) + TEİAŞ", "4.90 TL/kWh", "Spot override + 0.42 kg CO₂/kWh avoided tracked live"),
    ]):
        x = 0.95 + idx * 3.9
        _add_rect(sb, x, 5.25, 3.65, 1.25, RGBColor(30, 41, 59), border=TEAL)
        _add_text(sb, x + 0.16, 5.34, 3.3, 0.28, win, size=11.5, bold=True, color=WHITE, font="Inter")
        _add_text(sb, x + 0.16, 5.65, 3.3, 0.36, rate, size=17.0, bold=True, color=TEAL_SOFT, font="Plus Jakarta Sans")
        _add_text(sb, x + 0.16, 6.06, 3.3, 0.36, note, size=10.5, color=RGBColor(203, 213, 225), font="Inter")

    # New Slide C (will be Slide 9): 08 • HARDWARE DRIVERS & OCPP 2.0.1 / ISO 15118
    sc = prs.slides.add_slide(blank)
    _style_light_slide(sc, "08 • FIELD EDGE & PROTOCOLS", "Modbus TCP, ESP32 PWM, OCPP 2.0.1 & ISO 15118", "9 / 12")
    hw_quads = [
        ("Modbus TCP Smart Meter Bridge", "edge_hw/modbus_meter.py reads 3-phase input registers (L1/L2/L3 A, V) via MBAP FC 0x04 and publishes MeterTelemetry to MQTT v5; verified against local TCP server.", TEAL),
        ("ESP32 1 kHz PWM Firmware", "edge_hw/esp32_cp_pwm.ino (+ platformio.ini) outputs IEC 61851-1 LEDC PWM duty (I / 0.6) on GPIO 18 with MQTT LWT; verified via g++ C++17 syntax test.", BLUE),
        ("OCPP 1.6J & 2.0.1 WebSocket", "/ocpp/{evse_id} negotiates both subprotocols: SetChargingProfile, BootNotification, SecurityEventNotification, TransactionEvent, Get/SetVariables, NotifyReport.", NAVY),
        ("ISO 15118 Plug & Charge", "Implements SignCertificate (SHA-256 CSR fingerprint), Get15118EVCertificate, and Authorize (eMAID contract) + interactive Device Model JSON inspector.", TEAL),
    ]
    for i, (t, d, col) in enumerate(hw_quads):
        x = 0.67 + (i % 2) * 6.12
        y = 1.65 + (i // 2) * 2.55
        _add_rect(sc, x, y, 5.88, 2.32, WHITE, border=BORDER)
        _add_rect(sc, x, y, 0.14, 2.32, col, rounded=False)
        _add_text(sc, x + 0.34, y + 0.22, 5.3, 0.38, t, size=16.5, bold=True, color=col, font="Plus Jakarta Sans")
        _add_text(sc, x + 0.34, y + 0.72, 5.3, 1.35, d, size=13.0, color=MUTED, font="Inter")

    # New Slide D (will be Slide 10): 09 • REAL KAGGLE DATASETS & LIVE CONSOLE
    sd = prs.slides.add_slide(blank)
    _style_light_slide(sd, "09 • REAL DATA & OPERATOR CONSOLE", "Ingested Kaggle Datasets & Live GitHub Pages UI", "10 / 12")
    _add_rect(sd, 0.67, 1.55, 6.05, 5.2, WHITE, border=BORDER)
    _add_text(sd, 0.88, 1.68, 5.6, 0.32, "3 Real Kaggle Datasets (Ingested via kagglehub)", size=13.5, bold=True, color=NAVY, font="Plus Jakarta Sans")
    sd.shapes.add_picture(str(assets["kaggle"]), Inches(0.78), Inches(2.06), width=Inches(5.82))
    _add_text(sd, 0.88, 4.48, 5.6, 2.1, "• uciml/electric-power-consumption (2.07M rows -> 400 V 3P)\n• anikannal/solar-power-generation (Plant_1 AC_POWER curve)\n• taranvee/smart-home-dataset (HomeC.csv 503k rows)\n• Live CSV Uploader: Auto-converts kW / W / MW to 3P Amps", size=12.0, color=MUTED, font="Inter")

    _add_rect(sd, 6.92, 1.55, 5.75, 5.2, WHITE, border=TEAL)
    _add_text(sd, 7.12, 1.68, 5.35, 0.32, "Live 3-View Operator Console (GitHub Pages)", size=13.5, bold=True, color=TEAL, font="Plus Jakarta Sans")
    sd.shapes.add_picture(str(ui_shot), Inches(7.05), Inches(2.08), width=Inches(5.48))
    _add_text(sd, 7.12, 5.32, 5.35, 1.3, "• Zero-install browser demo: coddiom.github.io/GridBalance/\n• Multi-site substation switcher & themed HS256 login dialog\n• Playwright CI verified: 0 console errors & 0 overflow (1920p & 390px)", size=11.8, color=MUTED, font="Inter")

    # Reorder slides cleanly:
    # Initial order after appending A(8), B(9), C(10), D(11):
    # [0:S1, 1:S2, 2:S3, 3:S4, 4:S5, 5:S6, 6:S7(stress), 7:S8(final), 8:SA, 9:SB, 10:SC, 11:SD]
    # Desired order: [S1, S2, S3, S4, S5, S6, SA, SB, SC, SD, S7(stress), S8(final)]
    # Move index 8, 9, 10, 11 before index 6!
    for idx in (8, 9, 10, 11):
        _move_slide(prs, idx, idx - 2)

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))
    return out_pptx


def main() -> None:
    assets = generate_all_assets(ASSETS_DIR)
    # Extract crisp security & fail-safe diagrams from pre-presentation Slide 6 for PDF report
    pre = Presentation(str(PRE_PPTX))
    sec_img = ASSETS_DIR / "fig4_broker_acl.png"
    lwt_img = ASSETS_DIR / "fig5_lwt_failsafe.png"
    sec_img.write_bytes(pre.slides[5].shapes[2].image.blob)
    lwt_img.write_bytes(pre.slides[5].shapes[3].image.blob)
    assets["sec_acl"] = sec_img
    assets["lwt_failsafe"] = lwt_img
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = render_final_report_pdf(assets, UI_SHOT, OUT_DIR / "GridBalance-IoT_Final_Report.pdf")
    pptx_path = build_final_presentation(assets, UI_SHOT, OUT_DIR / "GridBalance-IoT_Final_Presentation.pptx")

    zip_path = OUT_DIR / "GridBalance-IoT_COM473_Submission.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(pdf_path, arcname=pdf_path.name)
        zf.write(pptx_path, arcname=pptx_path.name)

    print("PDF :", pdf_path, f"({pdf_path.stat().st_size // 1024} KB)")
    print("PPTX:", pptx_path, f"({pptx_path.stat().st_size // 1024} KB)")
    print("ZIP :", zip_path, f"({zip_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
