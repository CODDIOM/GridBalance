"""Structural checks for the bundled COM473 submission deliverables."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from scripts.pptx_helpers import normalize_embedded_fonts
from scripts.submission_stats import CATEGORIES, classify

ROOT = Path(__file__).resolve().parent.parent
DELIVERABLES = ROOT / "deliverables"
P_NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
FONT_ORDER = ["font", "regular", "bold", "italic", "boldItalic"]


def _font_children(pptx: Path) -> list[list[str]]:
    with zipfile.ZipFile(pptx) as zf:
        root = ET.fromstring(zf.read("ppt/presentation.xml"))
    return [[child.tag.replace(P_NS, "") for child in entry] for entry in root.iter(P_NS + "embeddedFont")]


def test_embedded_font_order_in_delivered_deck() -> None:
    entries = _font_children(DELIVERABLES / "GridBalance-IoT_Final_Presentation.pptx")
    assert entries
    for tags in entries:
        ranks = [FONT_ORDER.index(tag) for tag in tags]
        assert ranks == sorted(ranks)


def test_normalize_embedded_fonts_reorders_children(tmp_path: Path) -> None:
    bad = tmp_path / "bad.pptx"
    xml = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:embeddedFontLst><p:embeddedFont><p:font typeface="Inter"/>'
        "<p:bold/><p:regular/></p:embeddedFont></p:embeddedFontLst>"
        "</p:presentation>"
    )
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("ppt/presentation.xml", xml)
        zf.writestr("keep.txt", "unchanged")
    normalize_embedded_fonts(bad)
    assert _font_children(bad) == [["font", "regular", "bold"]]
    with zipfile.ZipFile(bad) as zf:
        assert zf.read("keep.txt") == b"unchanged"


def test_pre_presentation_template_is_bundled_in_repo() -> None:
    """The deck build must work from a clean clone without an absolute template path."""
    template = DELIVERABLES / "pre_presentation_template.pptx"
    assert template.is_file()
    assert template.stat().st_size > 0


def test_submission_zip_contains_only_report_and_deck() -> None:
    zpath = DELIVERABLES / "GridBalance-IoT_COM473_Submission.zip"
    with zipfile.ZipFile(zpath) as zf:
        assert sorted(zf.namelist()) == [
            "GridBalance-IoT_Final_Presentation.pptx",
            "GridBalance-IoT_Final_Report.pdf",
        ]


def test_translation_coverage_tests_count_as_ui_category() -> None:
    assert classify("tests/test_tr_translation_coverage.py::test_keys") == CATEGORIES[0]
