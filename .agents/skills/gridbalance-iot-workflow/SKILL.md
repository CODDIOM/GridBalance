---
name: gridbalance-iot-workflow
description: >-
  GridBalance-IoT project workflow, 4-tier architecture invariants, safety
  bounds (IEC 61851-1 6-32 A and 100 A feeder cap <= 99 A), local verification
  pipeline (ruff, mypy, pytest, Playwright E2E), Kaggle dataset ingestion, and
  academic submission build steps. Use when editing backend, simulators, edge,
  frontend, or deliverable scripts in this repository.
---

# GridBalance-IoT Development & Verification Workflow

## Architecture & Safety Invariants

Preserve the 4-tier architecture and electrical safety limits at all times:

1. **Tiers**: Virtual Edge (`simulators/`, `edge_hw/`) $\leftrightarrow$ MQTT v5 (`infra/mosquitto/`) $\leftrightarrow$ FastAPI Control Core (`backend/`) $\leftrightarrow$ Web UI (`frontend/`, mirrored to `docs/`).
2. **IEC 61851-1 Pilot Current**: Per-EVSE pilot range is strictly `6 A – 32 A` (or `0 A` when suspended).
3. **100 A Main Feeder Cap**: Effective safe ceiling is `<= 99 A` (`feeder_limit_a = 100.0`, safety margin preserved; `breaker_exceedance_pct == 0.0%`).
4. **Module Size Guard**: Keep every `.py`, `.js`, and `.html` file inside `backend/`, `frontend/`, and `simulators/` at `<= 500` lines (enforced by tests).

## Standard Verification Pipeline

Run these checks from the repository root before committing:

```bash
uv run ruff check backend/ shared/ simulators/ edge_hw/
uv run mypy backend/ shared/ simulators/ edge_hw/
uv run pytest -v
```

For full live demo + Playwright browser verification:

```bash
uv run python scripts/run_demo.py
uv run pytest tests/test_browser_e2e.py -v
```

## Datasets & Submission Deliverables

- **Kaggle Replay Profiles**: `scripts/ingest_kaggle_datasets.py` ingests real datasets (`uciml`, `anikannal`, `taranvee`) into simulator replay profiles.
- **PDF Report, PPTX Slides & ZIP**: `scripts/build_submission.py` builds the final deliverables.

## Git Rule

Follow `AGENTS.md`: after modifying project files, run tests, check `git status` (never stage `.venv/`, `gridbalance.db`, `infra/mosquitto/certs/`, or `__pycache__/`), commit, and push to `origin master`.
