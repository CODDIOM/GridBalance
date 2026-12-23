"""Production monitoring: operational metrics, Prometheus alert rules and Grafana provisioning."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from backend.backup import BACKUP_PREFIX
from backend.control_core import ControlCoreState
from backend.main import app
from backend.routers.security import reset_rate_limiter

ROOT = Path(__file__).resolve().parent.parent
ALERTS = ROOT / "infra" / "monitoring" / "alerts.yml"
PROMETHEUS = ROOT / "infra" / "monitoring" / "prometheus.yml"
DASHBOARD = ROOT / "infra" / "monitoring" / "grafana-dashboard.json"
ALERTMANAGER = ROOT / "infra" / "monitoring" / "alertmanager.yml"
COMPOSE = ROOT / "docker-compose.monitoring.yml"

EXPECTED_ALERTS = {
    "GridBalanceTargetDown",
    "GridBalanceDatabaseDown",
    "GridBalanceMqttDisconnected",
    "GridBalanceControlLoopStalled",
    "GridBalanceFeederOverLimit",
    "GridBalanceHeadroomLow",
    "GridBalanceBreakerExceedance",
    "GridBalanceBackupMissing",
    "GridBalanceBackupStale",
    "GridBalanceAIPlanInfeasible",
    "GridBalanceAIPlanOverFeeder",
    "GridBalanceAIModelDegraded",
}


def _series(body: str) -> dict[str, str]:
    series: dict[str, str] = {}
    for line in body.splitlines():
        if not line or line.startswith("#"):
            continue
        name, _, value = line.partition(" ")
        series[name] = value.strip()
    return series


def _alert_rules() -> list[dict]:
    groups = yaml.safe_load(ALERTS.read_text(encoding="utf-8"))["groups"]
    return [rule for group in groups for rule in group["rules"]]


def test_metrics_export_operational_health_gauges(tmp_path, monkeypatch) -> None:
    reset_rate_limiter()
    backups = tmp_path / "backups"
    backups.mkdir()
    (backups / f"{BACKUP_PREFIX}20260101T000000Z.db.gz").write_bytes(b"x")
    monkeypatch.setenv("GRIDBALANCE_BACKUP_DIR", str(backups))
    prev_core = app.state.core
    core = ControlCoreState(":memory:")
    core.run_control_cycle()
    app.state.core = core
    try:
        body = TestClient(app).get("/metrics").text
        series = _series(body)
        assert series["gridbalance_up"] == "1"
        assert series["gridbalance_database_up"] == "1"
        assert series["gridbalance_mqtt_connected"] == "0"
        assert series["gridbalance_control_loop_age_seconds"] != "-1"
        assert float(series["gridbalance_uptime_seconds"]) >= 0
        assert series["gridbalance_total_cycles"].isdigit()
        assert series["gridbalance_backup_configured"] == "1"
        assert float(series["gridbalance_backup_age_seconds"]) >= 0
        assert series["gridbalance_backups_count"] == "1"
        assert float(series["gridbalance_feeder_effective_limit_a"]) <= 100
    finally:
        core.db.close()
        app.state.core = prev_core


def test_metrics_disable_unconfigured_backup_series(monkeypatch) -> None:
    monkeypatch.delenv("GRIDBALANCE_BACKUP_DIR", raising=False)
    prev_core = app.state.core
    core = ControlCoreState(":memory:")
    app.state.core = core
    try:
        series = _series(TestClient(app).get("/metrics").text)
        assert series["gridbalance_backup_configured"] == "0"
        assert series["gridbalance_backup_age_seconds"] == "-1.0"
        assert series["gridbalance_backups_count"] == "0"
    finally:
        core.db.close()
        app.state.core = prev_core


def test_alert_rules_cover_core_safety_and_backup() -> None:
    rules = _alert_rules()
    alerts = {rule["alert"]: rule for rule in rules if "alert" in rule}
    assert EXPECTED_ALERTS <= set(alerts)
    for name, rule in alerts.items():
        assert rule["expr"].strip(), f"{name} has no expression"
        assert rule["labels"]["severity"] in {"critical", "warning", "info"}
        assert rule["labels"]["component"]
        assert rule["annotations"]["summary"]
        assert re.fullmatch(r"\d+[smh]", rule["for"])

    # Every exported metric referenced in a rule must actually exist on /metrics.
    prev_core = app.state.core
    core = ControlCoreState(":memory:")
    app.state.core = core
    try:
        exported = {
            re.sub(r"\{[^}]*\}", "", name) for name in _series(TestClient(app).get("/metrics").text)
        }
    finally:
        core.db.close()
        app.state.core = prev_core
    referenced = {
        metric
        for rule in rules
        for metric in re.findall(
            r"\bgridbalance_[a-z0-9_]+\b", re.sub(r"\{[^}]*\}", "", rule["expr"])
        )
    }
    assert referenced <= exported, f"alert rules reference unexported metrics: {sorted(referenced - exported)}"


def test_metrics_export_ai_plan_and_model_gauges() -> None:
    """The AI gauges must follow the live fleet and never break scraping."""
    prev_core = app.state.core
    core = ControlCoreState(":memory:")
    core.dataset_hour = "11:00"
    for i in range(1, 5):
        evse = core.evses[f"evse-{i}"]
        evse.connected_vehicle = True
        evse.soc_pct = 20.0 + i * 5
        evse.target_soc_pct = 80.0
        evse.departure_minutes = 720
    app.state.core = core
    try:
        series = _series(TestClient(app).get("/metrics").text)
        assert float(series["gridbalance_ai_plan_evs_planned"]) == 4
        assert float(series["gridbalance_ai_plan_savings_tl"].strip()) >= 0
        assert float(series["gridbalance_ai_plan_peak_planned_a"]) <= 99.0
        assert series["gridbalance_ai_plan_feasible"] in {"0", "1"}
        assert float(series["gridbalance_ai_plan_shortfall_kwh"]) >= 0
        assert float(series['gridbalance_ai_model_mae_a{predictor="hybrid"}']) > 0
        # An idle fleet plans nothing, so the series must stay exportable with zeroed values.
        for evse in core.evses.values():
            evse.connected_vehicle = False
        idle = _series(TestClient(app).get("/metrics").text)
        assert float(idle["gridbalance_ai_plan_evs_planned"]) == 0
        assert float(idle["gridbalance_ai_plan_savings_tl"].strip()) == 0
    finally:
        core.db.close()
        app.state.core = prev_core


def test_prometheus_compose_and_grafana_are_wired_together() -> None:
    prometheus = yaml.safe_load(PROMETHEUS.read_text(encoding="utf-8"))
    assert "/etc/prometheus/alerts.yml" in prometheus["rule_files"]
    assert prometheus["global"]["evaluation_interval"]

    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    mounts = " ".join(compose["prometheus"]["volumes"])
    assert "alerts.yml" in mounts
    assert "grafana/provisioning" in " ".join(compose["grafana"]["volumes"])
    assert "grafana-dashboard.json" in " ".join(compose["grafana"]["volumes"])

    datasource = yaml.safe_load(
        (ROOT / "infra" / "monitoring" / "grafana" / "provisioning" / "datasources" / "prometheus.yml").read_text(
            encoding="utf-8"
        )
    )
    assert datasource["datasources"][0]["url"] == "http://prometheus:9090"
    assert datasource["datasources"][0]["isDefault"] is True

    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    panels = dashboard["panels"]
    assert len(panels) >= 8
    assert len({panel["id"] for panel in panels}) == len(panels)
    expressions = {target["expr"] for panel in panels for target in panel["targets"]}
    assert any("gridbalance_control_loop_age_seconds" in expr for expr in expressions)
    assert any("gridbalance_backup_age_seconds" in expr for expr in expressions)


def test_prometheus_forwards_alerts_to_alertmanager() -> None:
    prometheus = yaml.safe_load(PROMETHEUS.read_text(encoding="utf-8"))
    targets = [
        target
        for manager in prometheus["alerting"]["alertmanagers"]
        for static in manager["static_configs"]
        for target in static["targets"]
    ]
    assert "alertmanager:9093" in targets

    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    services = compose["services"]
    alertmanager = services["alertmanager"]
    assert any("alertmanager.yml" in mount for mount in alertmanager["volumes"])
    assert any("alertmanager-entrypoint.sh" in mount for mount in alertmanager["volumes"])
    assert alertmanager["entrypoint"] == ["/bin/sh", "/etc/alertmanager/entrypoint.sh"]
    assert "--config.expand-env" not in alertmanager.get("command", [])
    assert "9093:9093" in alertmanager["ports"]
    assert "alertmanager-data" in compose["volumes"]
    assert "alertmanager" in services["prometheus"]["depends_on"]
    assert "GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL" in alertmanager["environment"]
    # The channel survives docker-compose interpolation even when it starts with '#'.
    assert str(alertmanager["environment"]["GRIDBALANCE_ALERT_SLACK_CHANNEL"]).startswith("${")


def test_alertmanager_routes_every_severity_to_a_receiver() -> None:
    config = yaml.safe_load(ALERTMANAGER.read_text(encoding="utf-8"))
    receivers = {receiver["name"] for receiver in config["receivers"]}
    route = config["route"]
    assert route["receiver"] in receivers
    for child in route.get("routes", []):
        assert child["receiver"] in receivers
        assert child["matchers"]

    routed_severities = {
        matcher.split("=", 1)[1].strip('"')
        for child in route.get("routes", [])
        for matcher in child["matchers"]
        if matcher.startswith("severity=")
    }
    # Every severity used by the alert rules must reach a real receiver: critical gets its
    # own faster route, everything else falls through to the default route.
    rule_severities = {rule["labels"]["severity"] for rule in _alert_rules() if "alert" in rule}
    assert routed_severities == {"critical"}
    assert "warning" in rule_severities and "critical" in rule_severities

    # The receiver must actually deliver somewhere once configured.
    slack = [cfg for receiver in config["receivers"] for cfg in receiver.get("slack_configs", [])]
    assert slack and all("${GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL}" in cfg["api_url"] for cfg in slack)
    assert all(cfg["send_resolved"] is True for cfg in slack)

    # The template is rendered at container start: quoted placeholders survive a
    # channel like '#gridbalance-alerts', and the fenced Slack block can be removed
    # when no webhook is configured.
    raw = ALERTMANAGER.read_text(encoding="utf-8")
    assert 'api_url: "${GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL}"' in raw
    assert 'channel: "${GRIDBALANCE_ALERT_SLACK_CHANNEL}"' in raw
    assert "# SLACK_CONFIG_START" in raw and "# SLACK_CONFIG_END" in raw

    inhibit = config["inhibit_rules"][0]
    assert inhibit["source_matchers"] == ['severity="critical"']
    assert inhibit["target_matchers"] == ['severity="warning"']
    assert set(inhibit["equal"]) == {"component", "instance"}
