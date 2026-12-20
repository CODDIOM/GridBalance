"""Reusable PowerPoint styling & shape helpers for COM473 deliverable scripts."""

from __future__ import annotations

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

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


def normalize_embedded_fonts(pptx_path) -> None:
    """Sort p:embeddedFont children into OOXML schema order (font, regular, bold, italic, boldItalic)."""
    import xml.etree.ElementTree as ET
    import zipfile
    from pathlib import Path

    pptx_path = Path(pptx_path)
    p_ns = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    order = {"font": 0, "regular": 1, "bold": 2, "italic": 3, "boldItalic": 4}
    tmp = pptx_path.with_name(pptx_path.name + ".tmp")
    with zipfile.ZipFile(pptx_path, "r") as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "ppt/presentation.xml":
                root = ET.fromstring(data)
                changed = False
                for entry in root.iter(p_ns + "embeddedFont"):
                    kids = list(entry)
                    ordered = sorted(kids, key=lambda el: order.get(el.tag.replace(p_ns, ""), 99))
                    if [k.tag for k in ordered] != [k.tag for k in kids]:
                        changed = True
                        for k in kids:
                            entry.remove(k)
                        for k in ordered:
                            entry.append(k)
                if changed:
                    data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
            dst.writestr(item, data)
    tmp.replace(pptx_path)
