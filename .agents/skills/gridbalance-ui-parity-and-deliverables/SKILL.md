---
name: gridbalance-ui-parity-and-deliverables
description: >-
  GridBalance-IoT frontend UI parity, static GitHub Pages demo sync (`demo-sim.js`),
  Playwright E2E verification (`1920x1080`, `2560x1440`, `390x844`), and submission
  deliverables pipeline (`Final_Report.pdf`, `Final_Presentation.pptx`, `Submission.zip`, `sunum.pdf`).
  Use when updating `frontend/`, `docs/`, or `scripts/build_submission.py`.
---

# GridBalance-IoT UI Parity & Deliverables Guide

## 1. 3-View Nordic-Slate Console & Demo Parity

- **3 Views (`frontend/index.html`, `frontend/styles.css`):**
  1. `Overview`: 100 A Feeder gauge, interactive `0–95 A` Base Load slider, Real-Time Load Chart, clickable Flow Topology (`Feeder -> Control Core -> EVSE-1..4`), and 3 Quick-Navigate Portal Cards.
  2. `Chargers & Control`: 4-bay EVSE cards (`DLM Cap` chips, 13-model EV catalog + custom EV modal, `Plug/Unplug EV`, persistent `Advanced Controls`), Scenario bar, and dual Chart.js graphs.
  3. `Audit & Sessions`: 2-column CPO cockpit (8 KPI tiles, active/completed sessions, live Savings & EVSE Power charts, `SHA-256` Alert Feed, clickable OCPP Console, `COM473 SLA 100% PASS` bars).
- **Strict Parity Rules:**
  - Every API/simulation capability added to `backend/` MUST be mirrored in `frontend/demo-sim.js` + `frontend/demo-state.js` so `https://coddiom.github.io/GridBalance/` works offline/zero-install.
  - Preserve `Autopilot` closed-loop behavior (`Auto-Thermal > 65°C`, `Auto-BESS <= 20 A`, `Auto-Balance`) and `site2` (160 A) persistence.
  - Bump `?v=3.x.y` on `styles.css` in `frontend/index.html` after CSS edits and keep all `frontend/` `.html`/`.js` files `<= 500` lines.

## 2. Verification Before Pushing UI Changes

```bash
uv run ruff check backend/ shared/ simulators/ edge_hw/
uv run mypy backend/ shared/ simulators/ edge_hw/
GRIDBALANCE_BROWSER_E2E=1 uv run pytest tests/test_browser_e2e.py tests/test_ev_catalog_custom.py -v
```

## 3. Rebuilding Academic Deliverables (`deliverables/`)

- **Build command:**
  ```bash
  uv run --with python-pptx --with matplotlib --with playwright --with defusedxml --with lxml python scripts/build_submission.py
  ```
- **Outputs:** `deliverables/GridBalance-IoT_Final_Report.pdf`, `deliverables/GridBalance-IoT_Final_Presentation.pptx`, `deliverables/GridBalance-IoT_COM473_Submission.zip` (excludes `sunum.pdf`), and `deliverables/sunum.pdf`.
- Always validate PPTX XML after rebuilding:
  ```bash
  uv run --with python-pptx --with defusedxml --with lxml python .agents/skills/pptx/scripts/office/validate.py deliverables/GridBalance-IoT_Final_Presentation.pptx
  ```
