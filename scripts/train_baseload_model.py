"""Train the GridBalance-IoT base-load model (ridge regression on Fourier features) and export it.

Pure Python (no numpy/scikit-learn) so the *same* coefficients run in the FastAPI backend and in the
static GitHub Pages demo (frontend/ai-model.js). Validation is leave-one-dataset-out (LODO) on the three
real datasets shipped in data/, compared against a persistence baseline at several forecast horizons.

Usage: uv run python scripts/train_baseload_model.py
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ["istanbul_campus_dataset", "uci_kaggle_24h", "smart_home_24h"]
HARMONICS = 3
LAMBDA = 0.5
TAU_H = 3.0
HORIZONS_H = [2, 4, 6, 12]


def load_dataset(name: str) -> list[tuple[float, float, float]]:
    data = json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))
    return [(float(s["hour"].split(":")[0]), float(s["base_load_a"]), float(s.get("solar_a", 0.0))) for s in data["samples"]]


def features(hour: float) -> list[float]:
    feats = [1.0]
    for k in range(1, HARMONICS + 1):
        ang = 2.0 * math.pi * k * hour / 24.0
        feats += [math.sin(ang), math.cos(ang)]
    return feats


def solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))) / m[i][i]
    return x


def fit(points: list[tuple[float, float, float]]) -> list[float]:
    xs = [features(h) for h, _, _ in points]
    ys = [y for _, y, _ in points]
    p = len(xs[0])
    xtx = [[sum(x[i] * x[j] for x in xs) + (LAMBDA if (i == j and i > 0) else 0.0) for j in range(p)] for i in range(p)]
    xty = [sum(x[i] * y for x, y in zip(xs, ys)) for i in range(p)]
    return solve(xtx, xty)


def predict(w: list[float], hour: float) -> float:
    return sum(a * b for a, b in zip(w, features(hour)))


def interp_solar(points: list[tuple[float, float, float]], hour: int) -> float:
    pts = sorted((h, s) for h, _, s in points)
    ext = [(h - 24.0, s) for h, s in pts] + pts + [(h + 24.0, s) for h, s in pts]
    for (h0, s0), (h1, s1) in zip(ext, ext[1:]):
        if h0 <= hour <= h1:
            return s0 if h1 == h0 else s0 + (s1 - s0) * (hour - h0) / (h1 - h0)
    return 0.0


def validate(data: dict[str, list[tuple[float, float, float]]]) -> dict:
    errs: dict[str, dict[int, list[float]]] = {m: {k: [] for k in HORIZONS_H} for m in ("persistence", "ridge", "hybrid")}
    for held in data:
        w = fit([p for n, pts in data.items() if n != held for p in pts])
        by_hour = {h: y for h, y, _ in data[held]}
        for h0, y0, _ in data[held]:
            for k in HORIZONS_H:
                h1 = (h0 + k) % 24
                if h1 not in by_hour:
                    continue
                truth = by_hour[h1]
                ridge = predict(w, h1)
                hybrid = ridge + (y0 - predict(w, h0)) * math.exp(-k / TAU_H)
                errs["persistence"][k].append(abs(y0 - truth))
                errs["ridge"][k].append(abs(ridge - truth))
                errs["hybrid"][k].append(abs(hybrid - truth))
    mae = {m: {str(k): round(sum(v) / len(v), 2) for k, v in per.items() if v} for m, per in errs.items()}
    n_pairs = {str(k): len(errs["persistence"][k]) for k in HORIZONS_H}
    overall = {m: round(sum(sum(v) for v in per.values()) / sum(len(v) for v in per.values()), 2) for m, per in errs.items()}
    return {
        "method": "leave-one-dataset-out",
        "horizons_h": HORIZONS_H,
        "mae_a": mae,
        "mae_overall_a": overall,
        "n_pairs": n_pairs,
    }


def dataset_digest(data: dict[str, list[tuple[float, float, float]]]) -> str:
    """SHA-256 of the training samples, so the model card proves which data produced the weights."""
    payload = json.dumps(
        {
            name: [[round(h, 3), round(y, 3), round(s, 3)] for h, y, s in pts]
            for name, pts in sorted(data.items())
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_model() -> dict:
    """Fit the shipped model and return it as a JSON-serialisable dict (deterministic, no timestamps)."""
    data = {n: load_dataset(n) for n in DATASETS}
    all_points = [p for pts in data.values() for p in pts]
    weights = fit(all_points)
    solar = [round(sum(interp_solar(pts, h) for pts in data.values()) / len(data), 2) for h in range(24)]
    validation = validate(data)
    return {
        "model": "ridge_fourier_v1",
        "description": "Ridge regression on 24h Fourier features (3 harmonics) + decaying live-offset correction",
        "period_h": 24,
        "harmonics": HARMONICS,
        "lambda": LAMBDA,
        "tau_h": TAU_H,
        "weights": [round(w, 6) for w in weights],
        "solar_profile_a": solar,
        "training": {"datasets": DATASETS, "samples": len(all_points), "datasets_sha256": dataset_digest(data)},
        "validation": validation,
    }


def main() -> None:
    model = build_model()
    (ROOT / "data" / "ml_baseload_model.json").write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    (ROOT / "frontend" / "ai-model.js").write_text(
        "// Generated by scripts/train_baseload_model.py - do not edit by hand.\n"
        f"window.GridBalanceAIModel = {json.dumps(model)};\n",
        encoding="utf-8",
    )
    print(json.dumps(model["validation"], indent=2))


if __name__ == "__main__":
    main()
