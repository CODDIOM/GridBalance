"""Generate 300-DPI benchmark/architecture figures and logo PNG for submission deliverables."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent


def _plot_stress_test(out_dir: Path) -> Path:
    rows = list(csv.DictReader((ROOT / "docs" / "stress_test_report.csv").open(encoding="utf-8")))
    ts = [int(r["time_s"]) for r in rows]
    base = [float(r["base_load_a"]) for r in rows]
    managed = [float(r["managed_total_a"]) for r in rows]
    unmanaged = [float(r["unmanaged_total_a"]) for r in rows]

    fig, ax = plt.subplots(figsize=(8.6, 4.1), dpi=300)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#f8fafc")

    ax.axhline(100.0, color="#dc2626", linestyle="--", linewidth=1.6, label="100 A Main Breaker Trip Limit")
    ax.axhspan(100.0, 168.0, color="#fee2e2", alpha=0.42)
    ax.plot(ts, unmanaged, color="#ea580c", linestyle=":", linewidth=2.3, marker="o", markersize=3.5, label="Unmanaged Charging (Peak 156.0 A)")
    ax.plot(ts, managed, color="#0d9488", linewidth=2.7, marker="s", markersize=4.0, label="GridBalance-IoT Closed-Loop (<= 99.0 A)")
    ax.fill_between(ts, 0, base, color="#94a3b8", alpha=0.28, label="Building Base Load (A)")

    for x, lbl in [(4, "Idle\n(45 A)"), (19, "3 EVs Plugged\n(141 A -> 99 A)"), (37, "HVAC Surge\n(156 A -> 99 A)"), (52, "1 EV Full\n(124 A -> 99 A)")]:
        ax.text(x, 174, lbl, ha="center", va="top", fontsize=8, fontweight="bold", color="#334155")

    ax.set_ylim(0, 180)
    ax.set_xlim(0, 58)
    ax.set_xlabel("Elapsed Test Time (seconds)", fontsize=9.5, fontweight="bold", color="#1e293b")
    ax.set_ylabel("Phase Current (A)", fontsize=9.5, fontweight="bold", color="#1e293b")
    ax.set_title("60-Second Feeder Stress Test: GridBalance-IoT vs. Unmanaged Charging", fontsize=11, fontweight="bold", color="#0f172a", pad=10)
    ax.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
    ax.legend(loc="lower right", fontsize=8.2, frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1")
    plt.tight_layout()

    out = out_dir / "fig1_stress_test.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def _plot_kaggle_24h(out_dir: Path) -> Path:
    uci = json.loads((ROOT / "data" / "uci_kaggle_24h.json").read_text(encoding="utf-8"))["samples"]
    home = json.loads((ROOT / "data" / "smart_home_24h.json").read_text(encoding="utf-8"))["samples"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 3.8), dpi=300, sharey=True)
    fig.patch.set_facecolor("#ffffff")

    for ax, samples, title in [
        (ax1, uci, "UCI Electric Power + Solar Plant 1 (12x 2h)"),
        (ax2, home, "Kaggle Smart Home HomeC.csv (24x 1h)"),
    ]:
        ax.set_facecolor("#f8fafc")
        hrs = [int(s["hour"][:2]) for s in samples]
        base = [float(s["base_load_a"]) for s in samples]
        solar = [float(s["solar_a"]) for s in samples]
        net = [max(0.0, b - pv) for b, pv in zip(base, solar)]

        ax.axvspan(17, 22, color="#fef3c7", alpha=0.55, label="EPDK Peak (4.90 TL)")
        ax.plot(hrs, base, color="#475569", linewidth=2.0, linestyle="--", marker="o", markersize=3.5, label="Gross Base Load (A)")
        ax.plot(hrs, net, color="#0284c7", linewidth=2.4, marker="s", markersize=3.5, label="Net Base After PV (A)")
        ax.fill_between(hrs, 0, solar, color="#f59e0b", alpha=0.28, label="Solar PV Offset (A)")
        ax.set_title(title, fontsize=9.8, fontweight="bold", color="#0f172a")
        ax.set_xlabel("Hour of Day (00:00–23:00)", fontsize=8.8, color="#334155")
        ax.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
        ax.set_xlim(min(hrs), max(hrs))
        ax.set_ylim(0, 82)
    ax1.set_ylabel("Current (A @ 400 V 3P)", fontsize=9, fontweight="bold", color="#1e293b")
    ax2.legend(loc="upper left", fontsize=7.5, frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1")
    plt.tight_layout()

    out = out_dir / "fig2_kaggle_24h.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def _plot_architecture(out_dir: Path) -> Path:
    fig, ax = plt.subplots(figsize=(9.6, 3.6), dpi=300)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")
    ax.axis("off")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 42)

    tiers = [
        (2, 22, "#0d9488", "TIER 1 · EDGE & HIL", "Simulators + edge_hw/\n• EVSE-1..4 (IEC 6A–32A)\n• ESP32 1 kHz PWM (.ino)\n• Modbus TCP Meter (FC04)\n• MQTT LWT Heartbeat (4s)"),
        (27, 22, "#0284c7", "TIER 2 · BROKER", "Mosquitto MQTT v5\n• TLS 1.3 + Per-Device ACL\n• QoS 1 Telemetry & Cmd\n• Offline LWT (<0.5s)\n• Command Spoof Blocking"),
        (52, 22, "#0f172a", "TIER 3 · CONTROL CORE", "FastAPI (2s Autopilot)\n• Phase-Aware + Auto-DER\n• Auto-Thermal (>65°C)\n• OCPP 2.0.1 + ISO15118\n• HS256 + SHA-256 Chain"),
        (77, 21, "#0369a1", "TIER 4 · CONSOLE", "4-View CPO Cockpit\n• Overview + Portals\n• Chargers & DLM Caps\n• AI Planner (ML)\n• Audit & Prometheus"),
    ]
    for x, w, col, title, body in tiers:
        box = mpatches.FancyBboxPatch((x, 4), w, 33, boxstyle="round,pad=0.6,rounding_size=1.8", linewidth=1.6, edgecolor=col, facecolor="#f8fafc")
        ax.add_patch(box)
        hdr = mpatches.FancyBboxPatch((x, 30.5), w, 6.5, boxstyle="round,pad=0.4,rounding_size=1.4", linewidth=0, facecolor=col)
        ax.add_patch(hdr)
        ax.text(x + w / 2, 33.7, title, ha="center", va="center", fontsize=8.3, fontweight="bold", color="#ffffff")
        ax.text(x + 1.0, 17.5, body, ha="left", va="center", fontsize=7.9, linespacing=1.75, color="#1e293b")

    for ax_x in (24.3, 49.3, 74.3):
        ax.annotate("", xy=(ax_x + 2.4, 20.5), xytext=(ax_x - 0.1, 20.5), arrowprops={"arrowstyle": "<->", "color": "#0d9488", "lw": 2.0})

    plt.tight_layout()
    out = out_dir / "fig3_architecture.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def _render_logo_png(out_dir: Path) -> Path:
    import shutil

    from playwright.sync_api import sync_playwright

    svg_text = (ROOT / "frontend" / "logo.svg").read_text(encoding="utf-8")
    out = out_dir / "logo_256.png"
    chrome_bin = shutil.which("google-chrome") or shutil.which("chromium")
    launch_kwargs: dict = {"headless": True}
    if chrome_bin:
        launch_kwargs["executable_path"] = chrome_bin
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": 256, "height": 256}, device_scale_factor=2)
        svg_scaled = svg_text.replace("<svg ", '<svg width="256" height="256" ')
        page.set_content(f"<html><body style='margin:0;background:transparent;'>{svg_scaled}</body></html>")
        page.screenshot(path=str(out), omit_background=True)
        browser.close()
    return out


def _plot_test_results(out_dir: Path) -> Path:
    from scripts.submission_stats import category_counts

    total, per = category_counts()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 3.7), dpi=300, gridspec_kw={"width_ratios": [1.0, 1.1]})
    fig.patch.set_facecolor("#ffffff")

    # Left: automated test suite breakdown (counts come from the real pytest collection)
    ax1.set_facecolor("#f8fafc")
    cats = list(per.keys())[::-1]
    counts = [per[c] for c in cats]
    colors = ["#0284c7", "#0f172a", "#0369a1", "#14b8a6", "#7c6cf0", "#0d9488"]
    bars1 = ax1.barh(cats, counts, color=colors, height=0.58)
    for bar, c in zip(bars1, counts):
        ax1.text(c + 1.5, bar.get_y() + bar.get_height() / 2, str(c), va="center", fontsize=8.4, fontweight="bold", color="#0f172a")
    ax1.set_xlim(0, max(counts) * 1.18)
    ax1.set_xlabel(f"Test cases ({total} collected)", fontsize=8.6, fontweight="bold", color="#1e293b")
    ax1.set_title("Automated test suite", fontsize=9.8, fontweight="bold", color="#0f172a")
    ax1.tick_params(axis="both", labelsize=7.8)
    ax1.grid(True, axis="x", linestyle="--", alpha=0.35, color="#cbd5e1")

    # Right: measured value as a share of the allowed budget (upper bounds where the test only asserts a ceiling)
    ax2.set_facecolor("#f8fafc")
    metrics = [
        "Breaker exceedance\n0.0 % (limit 0 %)",
        "4-EVSE allocation\n0.015 ms (limit 2000 ms)",
        "100-EVSE cycle\n< 50 ms asserted (limit 2000 ms)",
        "MQTT LWT recovery\n< 0.5 s (limit 6.0 s)",
    ]
    used_pct = [0.0, 0.00075, 2.5, 8.3]
    labels = ["0 %", "0.0008 %", "≤ 2.5 %", "≤ 8.3 %"]
    bars2 = ax2.barh(metrics, used_pct, color=["#0d9488", "#0d9488", "#0284c7", "#0369a1"], height=0.55)
    for bar, val, lbl in zip(bars2, used_pct, labels):
        ax2.text(val + 1.8, bar.get_y() + bar.get_height() / 2, lbl, va="center", fontsize=8.2, fontweight="bold", color="#0f172a")
    ax2.axvline(100.0, color="#dc2626", linestyle="--", linewidth=1.4, label="Allowed limit (100 %)")
    ax2.set_xlim(0, 112)
    ax2.set_xlabel("Share of allowed limit used (lower is better)", fontsize=8.6, fontweight="bold", color="#1e293b")
    ax2.set_title("Measured results vs. proposal limits", fontsize=9.8, fontweight="bold", color="#0f172a")
    ax2.tick_params(axis="both", labelsize=7.6)
    ax2.grid(True, axis="x", linestyle="--", alpha=0.35, color="#cbd5e1")
    ax2.legend(loc="lower right", fontsize=7.6, frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1")

    plt.tight_layout()
    out = out_dir / "fig4_test_results.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    return out


def _plot_protocol_diagram(out_dir: Path) -> Path:
    from scripts.protocol_diagram_html import render_protocol_diagram

    return render_protocol_diagram(out_dir / "fig5_protocol_architecture.png")


def generate_all_assets(out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    return {
        "stress": _plot_stress_test(out_dir),
        "kaggle": _plot_kaggle_24h(out_dir),
        "arch": _plot_architecture(out_dir),
        "protocol_arch": _plot_protocol_diagram(out_dir),
        "test_results": _plot_test_results(out_dir),
        "logo": _render_logo_png(out_dir),
    }


if __name__ == "__main__":
    dest = ROOT / "deliverables" / "_assets"
    print(generate_all_assets(dest))
