"""Update the final COM473 PPTX in place: version/test counts, fresh UI screenshots, and a test-results slide.

Usage:
    uv run --with python-pptx --with pillow python scripts/update_final_presentation.py \
        --pptx deliverables/GridBalance-IoT_Final_Presentation.pptx \
        --chart <fig4_test_results.png> --shots <dir with overview/chargers/audit .png>
"""

from __future__ import annotations

import argparse
import io
import re
from pathlib import Path
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

NAVY = RGBColor(15, 23, 42)
BG_LIGHT = RGBColor(244, 247, 251)
WHITE = RGBColor(255, 255, 255)
BORDER = RGBColor(203, 213, 225)
MUTED = RGBColor(71, 85, 105)
TEAL = RGBColor(13, 148, 136)

def _text_replacements() -> list[tuple[str, str]]:
    """Build the version/test-count rewrites from the live project statistics."""
    from scripts.submission_stats import category_counts
    from shared.config import APP_VERSION

    total, _ = category_counts()
    return [
        ("v3.42.2", f"v{APP_VERSION}"),
        ("v3.43.3", f"v{APP_VERSION}"),
        ("150 / 150", f"{total} / {total}"),
        ("150/150", f"{total}/{total}"),
        ("152 / 152", f"{total} / {total}"),
        ("152/152", f"{total}/{total}"),
        ("150 CI tests", f"{total} CI tests"),
        ("152 CI tests", f"{total} CI tests"),
        ("12 • VERIFIED FINAL RESULTS", "13 • VERIFIED FINAL RESULTS"),
    ]
FOOTER_RE = re.compile(r"^(\d+) / 13$")


def _iter_text_frames(slide):
    for shape in slide.shapes:
        if shape.has_text_frame:
            yield shape.text_frame
    if slide.has_notes_slide:
        yield slide.notes_slide.notes_text_frame


def _update_text(prs: Any) -> int:
    changed = 0
    for slide in prs.slides:
        for tf in _iter_text_frames(slide):
            for para in tf.paragraphs:
                for run in para.runs:
                    new = run.text
                    for old, repl in _text_replacements():
                        new = new.replace(old, repl)
                    m = FOOTER_RE.match(new.strip())
                    if m:
                        new = f"{m.group(1)} / 14"
                    if new != run.text:
                        run.text = new
                        changed += 1
    return changed


def _replace_picture(slide, shape_name: str, png_path: Path) -> None:
    shape = next(s for s in slide.shapes if s.name == shape_name and s.shape_type == 13)
    img = Image.open(png_path).convert("RGB").resize((1600, 900), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    rid = shape._element.blipFill.blip.rEmbed  # noqa: SLF001
    slide.part.related_part(rid)._blob = buf.getvalue()  # noqa: SLF001


def _text(slide, x, y, w, h, text, size, bold=False, color=NAVY, font="Inter", align=PP_ALIGN.LEFT):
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


def _card(slide, x, y, w, h, value, label):
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    box.adjustments[0] = 0.08
    box.shadow.inherit = False
    box.fill.solid()
    box.fill.fore_color.rgb = WHITE
    box.line.color.rgb = BORDER
    box.line.width = Pt(1.0)
    _text(slide, x + 0.15, y + 0.08, w - 0.3, 0.45, value, 20, True, TEAL, "Plus Jakarta Sans")
    _text(slide, x + 0.15, y + 0.55, w - 0.3, 0.3, label, 10.5, False, MUTED)


def _add_results_slide(prs: Any, chart: Path) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG_LIGHT
    _text(slide, 0.67, 0.50, 11.8, 0.22, "12 • TEST RESULTS", 10.5, True, TEAL)
    _text(slide, 0.67, 0.76, 12.0, 0.48, "What we measured, and how it compares to the limits", 27, True, NAVY, "Plus Jakarta Sans")
    pic_w = 10.6
    pic_h = pic_w * 3.7 / 9.6
    slide.shapes.add_picture(str(chart), Inches((13.333 - pic_w) / 2), Inches(1.5), Inches(pic_w), Inches(pic_h))
    from scripts.submission_stats import category_counts

    total_tests, _ = category_counts()
    cards = [
        (f"{total_tests} / {total_tests}", "automated tests passed"),
        ("0.0 %", "breaker exceedance (≤ 99 A)"),
        ("0.015 ms", "4-EVSE allocation time"),
        ("< 50 ms", "100-EVSE cycle (limit 2 s)"),
    ]
    cw, gap, x0, y = 2.85, 0.25, 0.67, 5.95
    for i, (value, label) in enumerate(cards):
        _card(slide, x0 + i * (cw + gap), y, cw, 0.95, value, label)
    _text(slide, 0.67, 7.05, 9.5, 0.25, "GridBalance-IoT · COM473 Final Presentation", 9.5, False, MUTED)
    _text(slide, 11.5, 7.05, 1.15, 0.25, "13 / 14", 9.5, True, MUTED, align=PP_ALIGN.RIGHT)
    slide.notes_slide.notes_text_frame.text = (
        f"Left chart: how our {total_tests} automated tests split across areas (UI/docs/demo parity, OCPP, security and scale, "
        "control core and APIs, one browser test). Right chart: each measured value as a share of the limit we promised. "
        "For the 100-EVSE run and the LWT recovery the tests only assert a ceiling (under 50 ms, under 0.5 s), "
        "so those bars show the ceiling, not an exact measurement. Breaker exceedance was 0.0 %."
    )
    # move the new slide in front of the final "Thank you" slide
    lst = prs.slides._sldIdLst  # noqa: SLF001
    el = lst[-1]
    lst.remove(el)
    lst.insert(len(lst) - 1, el)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", type=Path, required=True)
    ap.add_argument("--chart", type=Path, required=True)
    ap.add_argument("--shots", type=Path, required=True)
    args = ap.parse_args()

    prs = Presentation(str(args.pptx))
    console = prs.slides[10]
    _replace_picture(console, "Picture 10", args.shots / "overview.png")
    _replace_picture(console, "Picture 17", args.shots / "chargers.png")
    _replace_picture(console, "Picture 24", args.shots / "audit.png")
    changed = _update_text(prs)
    _add_results_slide(prs, args.chart)
    prs.save(str(args.pptx))
    from scripts.pptx_helpers import normalize_embedded_fonts

    normalize_embedded_fonts(args.pptx)
    print(f"text runs changed: {changed}; slides now: {len(prs.slides)}")


if __name__ == "__main__":
    main()
