# GridBalance-IoT Workspace Agent Rules

## Automatic Git Commit & Push Rule
- After completing **every** user prompt that creates or modifies project files in this repository, **automatically** run `git status`, stage changes (`git add -A`), commit with a clear message, and push to `origin master` (`git push -u origin master`) — even if the user does not explicitly ask to push.
- Never commit ignored runtime artifacts (`.venv/`, `gridbalance.db`, `infra/mosquitto/certs/`, `__pycache__/`).
- After pushing, report the commit hash and push status concisely.

## Project Standards
- Keep Python code typed, modular, and verified with `uv run pytest -v` before pushing.
- Preserve the 4-tier architecture (Virtual Edge $\leftrightarrow$ MQTT v5 $\leftrightarrow$ FastAPI Control Core $\leftrightarrow$ Web UI) and IEC 61851-1 (`6 A–32 A`) / `100 A` feeder safety bounds (`<= 99 A`).
