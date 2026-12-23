"""Coverage guard for the Turkish UI localization layer.

Alert rules and agent-insight rules are regex pattern tables on the frontend. These tests extract
every alert template and every insight rule output from the Python backend and the static demo,
then verify with Node that the Turkish translators actually rewrite all of them while English
mode stays byte-for-byte unchanged. i18n markup and script keys are also checked for parity.
"""

from __future__ import annotations

import ast
import itertools
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from backend.agent_rules import build_insights

ROOT = Path(__file__).resolve().parent.parent
expect_all_insights = {
    "R0-healthy",
    "R1-voltage-sag",
    "R2-voltage-swell",
    "R3-thermal-guard",
    "R4-congestion",
    "R5-phase-imbalance",
    "R6-bess-peak-shave",
    "R7-solar-capture",
    "R8-release-cap",
    "R9-offpeak-priority",
    "R10-offline-recovery",
    "R11-plan-infeasible",
    "R12-plan-savings",
}

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def _node(script: str, payload: Any = None) -> str:
    return subprocess.run(
        ["node", "-e", script],
        input=None if payload is None else json.dumps(payload),
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@needs_node
def test_i18n_dictionaries_and_markup_keys_stay_in_sync() -> None:
    script = r"""
        const fs = require("fs"), vm = require("vm");
        const ctx = {
          localStorage: { getItem: () => "en", setItem() {} },
          document: { querySelectorAll: () => [], getElementById: () => null, addEventListener() {}, dispatchEvent() {} },
          window: {}, CustomEvent: function () {}, console,
        };
        vm.createContext(ctx);
        for (const f of ["i18n.js", "i18n-extra.js"]) vm.runInContext(fs.readFileSync("frontend/" + f, "utf8"), ctx);
        const I18N = vm.runInContext("I18N", ctx);
        console.log(JSON.stringify({
          en: Object.keys(I18N.en),
          tr: Object.keys(I18N.tr),
          emptyEn: Object.entries(I18N.en).filter(([, v]) => !v).map(([k]) => k),
          emptyTr: Object.entries(I18N.tr).filter(([, v]) => !v).map(([k]) => k),
        }));
    """
    data = json.loads(_node(script))
    en, tr = set(data["en"]), set(data["tr"])
    assert not data["emptyEn"] and not data["emptyTr"]
    assert en == tr, f"EN/TR key drift: only-en={sorted(en - tr)} only-tr={sorted(tr - en)}"

    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    html_keys = set(re.findall(r'data-i18n(?:-html|-title|-placeholder)?="([^"]+)"', html))
    js_keys: set[str] = set()
    for path in (ROOT / "frontend").glob("*.js"):
        source = path.read_text(encoding="utf-8")
        js_keys.update(re.findall(r'\bt(?:Or)?\(\s*["\']([a-z0-9_]+)["\']', source))
    missing = (html_keys | js_keys) - en
    assert not missing, f"Keys used in markup/scripts but missing from I18N: {sorted(missing)}"


def _flatten_alert_expr(node: ast.AST) -> str | None:
    """Render an f-string / concatenation as a template where each interpolation becomes {X}."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = ""
        for value in node.values:
            out += str(value.value) if isinstance(value, ast.Constant) else "{X}"
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _flatten_alert_expr(node.left), _flatten_alert_expr(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.IfExp):
        return _flatten_alert_expr(node.body)
    return None


def _alert_templates() -> list[str]:
    templates: set[str] = set()
    for path in (ROOT / "backend").rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if ast.unparse(node.func).split(".")[-1] not in ("add_alert", "addAlert", "_alert"):
                continue
            message = next((_flatten_alert_expr(kw.value) for kw in node.keywords if kw.arg == "message"), None)
            if message is None and len(node.args) >= 3:
                message = _flatten_alert_expr(node.args[2])
            if message and len(message) > 10:
                templates.add(message)
    for path in (ROOT / "frontend").glob("*.js"):
        source = path.read_text(encoding="utf-8")
        pattern = r'addAlert\(\s*(?:"[^"]*"|\w+)\s*,\s*(?:"[^"]*"|\w+)\s*,\s*(`[^`]*`|"[^"]*")'
        for match in re.finditer(pattern, source):
            text = re.sub(r"\$\{[^}]+\}", "{X}", match.group(1)[1:-1])
            if len(text) > 10:
                templates.add(text)
    return sorted(t for t in templates if " " in t or len(t) > 14)


@needs_node
def test_every_alert_template_has_a_turkish_rule() -> None:
    templates = _alert_templates()
    assert len(templates) >= 60, f"alert extraction regressed: only {len(templates)} templates found"

    extract = r"""
        const fs = require("fs"), vm = require("vm");
        const src = fs.readFileSync("frontend/alert-tr.js", "utf8").replace("const RULES = [", "window.__RULES = [");
        const ctx = { window: {}, console };
        vm.createContext(ctx);
        vm.runInContext(src, ctx);
        console.log(JSON.stringify(ctx.window.__RULES.map((r) => r[0].source)));
    """
    regexes = [re.compile(source) for source in json.loads(_node(extract))]
    assert len(regexes) >= 70

    pool = [
        "evse-1", "12.3", "5", "shadow", "enabled", "enabled (solar capture + peak shaving)",
        "disabled (manual mode)", "plug", "Soft", "Reset", "tamper", "RFID-1", "EQUAL",
        "running", "later", "public", "1.25", "6.0", "80.0", "-", "x",
    ]
    filled: list[str] = []
    unmatched: list[str] = []
    for template in templates:
        parts = template.split("{X}")
        holes = len(parts) - 1
        if holes == 0:
            if any(rx.search(template) for rx in regexes):
                filled.append(template)
            else:
                unmatched.append(template)
            continue
        hit = next(
            (
                parts[0] + "".join(candidate + tail for candidate, tail in zip(combo, parts[1:]))
                for combo in itertools.product(pool, repeat=holes)
                if any(rx.search(parts[0] + "".join(c + t for c, t in zip(combo, parts[1:]))) for rx in regexes)
            ),
            None,
        )
        if hit is None:
            unmatched.append(template)
        else:
            filled.append(hit)
    assert not unmatched, f"Alert templates with no Turkish rule: {unmatched}"

    check = r"""
        global.window = {};
        require("./frontend/alert-tr.js");
        const msgs = JSON.parse(require("fs").readFileSync(0, "utf8"));
        const unchanged = msgs.filter((m) => window.translateAlert(m, true) === m);
        const enChanged = msgs.filter((m) => window.translateAlert(m, false) !== m);
        console.log(JSON.stringify({ total: msgs.length, unchanged, enChanged: enChanged.length }));
    """
    result = json.loads(_node(check, filled))
    assert result["total"] == len(templates)
    assert not result["unchanged"], f"Messages left in English: {result['unchanged'][:5]}"
    assert result["enChanged"] == 0


def _backend_insight_contexts() -> list[dict[str, Any]]:
    def base(**overrides: Any) -> dict[str, Any]:
        ctx: dict[str, Any] = {
            "eff_limit_a": 99.0, "safety_margin_a": 1.0, "base_load_a": 40.0, "net_base_a": 40.0,
            "solar_a": 0.0, "bess_a": 0.0, "bess_soc_pct": 80.0, "temp_c": 45.0, "voltage_v": 400.0,
            "imbalance_a": 2.0, "tariff_tier": "standard", "tariff_rate": 3.2, "auto_bess": True,
            "auto_thermal": True, "fleet_cap_a": None, "headroom_a": 58.0,
            "forecast": {"predicted_base_5m_a": 41.0, "congestion_risk": "low"},
            "active_evses": ["evse-1", "evse-2"], "active_count": 2, "offline_evses": [],
            "allocation_mode": "equal",
        }
        ctx.update(overrides)
        return ctx

    plan_sav = {
        "all_feasible": True, "evs_planned": 2, "savings_tl": 12.5, "savings_pct": 22.0,
        "planned_cost_tl": 44.0, "asap_cost_tl": 56.5, "peak_planned_total_a": 62.0,
        "peak_slot_hour": 19.0, "limit_a": 99.0, "infeasible": [], "shortfall_kwh": 0.0,
    }
    plan_inf = {**plan_sav, "all_feasible": False, "infeasible": ["evse-3"], "shortfall_kwh": 5.5}
    return [
        base(),
        base(voltage_v=365.0),
        base(voltage_v=425.0),
        base(temp_c=78.0, auto_thermal=False),
        base(headroom_a=8.0, forecast={"predicted_base_5m_a": 80.0, "congestion_risk": "high"}),
        base(eff_limit_a=60.0, headroom_a=8.0, forecast={"predicted_base_5m_a": 58.0, "congestion_risk": "high"}),
        base(imbalance_a=26.0),
        base(tariff_tier="peak", tariff_rate=4.2, base_load_a=70.0, net_base_a=70.0, bess_soc_pct=72.0, bess_a=0.0, auto_bess=False),
        base(solar_a=60.0, base_load_a=45.0, net_base_a=0.0, bess_soc_pct=50.0, auto_bess=False),
        base(fleet_cap_a=70.0, headroom_a=40.0),
        base(tariff_tier="off_peak", tariff_rate=1.8, headroom_a=50.0),
        base(offline_evses=["evse-2"]),
        base(plan=plan_inf),
        base(tariff_tier="peak", tariff_rate=4.2, plan=plan_sav),
    ]


@needs_node
def test_every_backend_agent_insight_translates_to_turkish() -> None:
    items: list[dict[str, Any]] = []
    for ctx in _backend_insight_contexts():
        items.extend(build_insights(ctx))
    assert {item["id"] for item in items} == expect_all_insights

    script = r"""
        global.window = {};
        require("./frontend/agent-tr.js");
        const items = JSON.parse(require("fs").readFileSync(0, "utf8"));
        const tr = items.map((i) => window.translateInsight(i, true));
        const en = items.map((i) => window.translateInsight(i, false));
        const misses = [];
        items.forEach((item, idx) => {
          const out = tr[idx];
          if (out.title === item.title) misses.push(item.id + " title: " + item.title);
          if (out.rationale === item.rationale) misses.push(item.id + " rationale: " + item.rationale.slice(0, 80));
          if (item.action && out.action.label === item.action.label) misses.push(item.id + " action: " + item.action.label);
          if (!item.action && out.action) misses.push(item.id + " unexpected action");
        });
        const enSame = en.every((x, i) => JSON.stringify(x) === JSON.stringify(items[i]));
        console.log(JSON.stringify({ misses, enSame }));
    """
    result = json.loads(_node(script, items))
    assert not result["misses"], f"Untranslated insights: {result['misses']}"
    assert result["enSame"] is True


@needs_node
def test_every_static_demo_agent_insight_translates_to_turkish() -> None:
    script = r"""
        const fs = require("fs"), vm = require("vm");
        const ctx = {
          window: {}, console, URLSearchParams, Date, Number, Math, JSON, Boolean, Object, Array, String,
        };
        vm.createContext(ctx);
        for (const file of ["agent-tr.js", "agent-rules.js"]) {
          vm.runInContext(fs.readFileSync("frontend/" + file, "utf8"), ctx);
        }
        const rules = ctx.window.GridBalanceAgentRules;
        const base = (o) => Object.assign({
          voltageV: 400, tempC: 45, thermalEnabled: true, headroom: 59, congestionRisk: "low",
          predictedBase5m: 41, effLimit: 100, netBase: 40, imbalanceA: 2, tariffTier: "standard",
          tariffRate: 3.2, bessSoc: 80, bessA: 0, baseLoadA: 40, bessEnabled: true, solarA: 0,
          fleetCap: null, adminOverride: false, activeCount: 2, allocationMode: "equal", offline: [],
          plan: { evsPlanned: 0, allFeasible: true },
        }, o || {});
        const planSav = {
          evsPlanned: 2, allFeasible: true, infeasible: [], shortfallKwh: 0, savingsPct: 22,
          savingsTl: 12.5, plannedCostTl: 44, asapCostTl: 56.5, peakPlannedTotalA: 62, peakSlotHour: 19,
        };
        const scenarios = [
          base(),
          base({ voltageV: 365 }), base({ voltageV: 425 }),
          base({ tempC: 78, thermalEnabled: false }),
          base({ headroom: 8, congestionRisk: "high", predictedBase5m: 80 }),
          base({ effLimit: 60, headroom: 8, congestionRisk: "high", predictedBase5m: 58 }),
          base({ imbalanceA: 26 }),
          base({ tariffTier: "peak", tariffRate: 4.2, baseLoadA: 70, bessSoc: 72, bessA: 0, bessEnabled: false }),
          base({ solarA: 60, baseLoadA: 45, bessSoc: 50, bessA: 0, bessEnabled: false }),
          base({ fleetCap: 70, headroom: 40 }),
          base({ tariffTier: "off_peak", tariffRate: 1.8, headroom: 50 }),
          base({ offline: ["evse-2"] }),
          base({ plan: { ...planSav, allFeasible: false, infeasible: ["evse-3"], shortfallKwh: 5.5 } }),
          base({ tariffTier: "peak", tariffRate: 4.2, plan: planSav }),
        ];
        const ids = new Set(), misses = [];
        for (const scenario of scenarios) {
          for (const item of rules.computeAgentInsights(scenario)) {
            ids.add(item.id);
            const out = ctx.window.translateInsight(item, true);
            if (out.title === item.title) misses.push(item.id + " title: " + item.title);
            if (out.rationale === item.rationale) misses.push(item.id + " rationale: " + item.rationale.slice(0, 80));
            if (item.action && out.action.label === item.action.label) misses.push(item.id + " action: " + item.action.label);
            if (ctx.window.translateInsight(item, false).title !== item.title) misses.push(item.id + " EN changed");
          }
        }
        console.log(JSON.stringify({ ids: [...ids].sort(), misses }));
    """
    result = json.loads(_node(script))
    assert set(result["ids"]) == expect_all_insights
    assert not result["misses"], f"Untranslated demo insights: {result['misses']}"


def test_dynamic_status_and_stress_strings_follow_turkish_toggle() -> None:
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    i18n = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "MQTT v5: Çevrimiçi" in app and "MQTT v5: Online" in app
    assert "Ort. Kısıtlama Gecikmesi:" in app and "Avg Throttle Latency:" in app
    assert "MQTT v5: Çevrimiçi" in i18n
    assert 'data-i18n="btn_reset"' in html and 'data-i18n="badge_live_charts"' in html
