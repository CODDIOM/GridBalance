"""Single source of truth for test-suite statistics used by report charts and tables."""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CATEGORIES = [
    "UI / Docs / Demo-parity checks",
    "OCPP & ISO 15118 protocol",
    "Security, audit & scale",
    "Control core, DER & telemetry API",
    "AI Planner & ML forecast",
    "Browser E2E (Playwright)",
]


def classify(test_id: str) -> str:
    """Map a pytest node id to a category using the test file and function name."""
    path, _, name = test_id.partition("::")
    fname = path.split("/")[-1]
    if "browser_e2e" in fname:
        return CATEGORIES[5]
    if "ai_planner" in fname:
        return CATEGORIES[4]
    if any(k in fname for k in ("security_acl", "scale_and_integrity", "production_readiness")):
        return CATEGORIES[2]
    if "tr_translation_coverage" in fname or "i18n" in fname or "submission_deliverables" in fname:
        return CATEGORIES[0]
    if any(k in name for k in ("parity", "docs_sync", "_ui_", "syntax_and_docs", "modularity", "theme", "slides_v", "toast_ui", "sync")):
        return CATEGORIES[0]
    if "ocpp" in name or "iso15118" in name or "ws_ocpp" in name:
        return CATEGORIES[1]
    return CATEGORIES[3]


def collect_test_ids() -> list[str]:
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [ln.strip() for ln in out.splitlines() if "::test_" in ln]


def category_counts() -> tuple[int, dict[str, int]]:
    ids = collect_test_ids()
    counts = Counter(classify(i) for i in ids)
    return len(ids), {c: counts.get(c, 0) for c in CATEGORIES}


def run_summary() -> dict[str, int]:
    """Collected, passed and skipped counts from one real run, so the report cannot overclaim."""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    tail = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    passed = int(re.search(r"(\d+) passed", tail).group(1)) if re.search(r"(\d+) passed", tail) else 0
    skipped = int(re.search(r"(\d+) skipped", tail).group(1)) if re.search(r"(\d+) skipped", tail) else 0
    return {"collected": len(collect_test_ids()), "passed": passed, "skipped": skipped}


if __name__ == "__main__":
    total, per = category_counts()
    print(total, per)
    print(run_summary())
