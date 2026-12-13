"""The written deck outline must name the same slides as the presenter script.

Both drift silently otherwise: an outline that still says "11 Slides" looks correct
until someone counts the slides in the room.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _slides_doc() -> str:
    return (ROOT / "docs" / "SLIDES.md").read_text(encoding="utf-8")


def test_slides_doc_outline_matches_presenter_script() -> None:
    from scripts.submission_sunum_pdf import SLIDE_SCRIPTS

    numbers = [int(str(n)) for n in re.findall(r"^## Slide (\d+) —", _slides_doc(), re.M)]
    assert numbers == list(range(1, len(SLIDE_SCRIPTS) + 1))


def test_slides_doc_header_states_the_real_length() -> None:
    from scripts.submission_sunum_pdf import SLIDE_SCRIPTS

    assert f"Deck ({len(SLIDE_SCRIPTS)} Slides)" in _slides_doc()


def test_presenter_script_numbers_its_cards_in_order() -> None:
    from scripts.submission_sunum_pdf import SLIDE_SCRIPTS

    assert [int(str(card["num"])) for card in SLIDE_SCRIPTS] == list(range(1, len(SLIDE_SCRIPTS) + 1))
