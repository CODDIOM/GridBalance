"""Production readiness tests: rate limiting, tracked schema migrations, and multi-site registry."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from backend.control_core import ControlCoreState
from backend.main import app
from backend.routers.security import reset_rate_limiter


def test_write_rate_limiter_enforces_429_and_retry_after(monkeypatch):
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_RATE_LIMIT_RPM", "2")
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        assert client.post("/api/tariff/spot", json={"spot_price_tl": 3.1}).status_code == 200
        assert client.post("/api/tariff/spot", json={"spot_price_tl": 3.2}).status_code == 200
        blocked = client.post("/api/tariff/spot", json={"spot_price_tl": 3.3})
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1
    finally:
        reset_rate_limiter()
        app.state.core = prev_core


def test_tracked_schema_migrations_and_multi_site_registry():
    reset_rate_limiter()
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        mig = client.get("/api/schema/migrations")
        assert mig.status_code == 200
        names = [m["name"] for m in mig.json()["migrations"]]
        assert names == [
            "001_session_cost_tl",
            "002_audit_hash_chain",
            "003_sites_registry",
            "004_agent_outcomes",
            "005_rate_limit_windows",
            "006_leader_election",
        ]

        # Primary site seeded; register and delete a secondary site
        reg = client.post(
            "/api/sites",
            json={
                "site_id": "site2",
                "name": "Engineering Block B Transformer",
                "feeder_limit_a": 160.0,
                "safety_margin_a": 2.0,
            },
        )
        assert reg.status_code == 200
        sites = client.get("/api/sites").json()
        assert [s["site_id"] for s in sites] == ["site1", "site2"]
        assert sites[1]["feeder_limit_a"] == 160.0

        # Primary site cannot be deleted; secondary site can
        assert client.delete("/api/sites/site1").status_code == 400
        assert client.delete("/api/sites/site2").status_code == 200
        assert [s["site_id"] for s in client.get("/api/sites").json()] == ["site1"]
    finally:
        app.state.core = prev_core


def test_default_demo_sites_allow_live_site2_switch():
    reset_rate_limiter()
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        sites = client.get("/api/sites").json()
        assert [s["site_id"] for s in sites] == ["site1", "site2"]
        assert [s["feeder_limit_a"] for s in sites] == [100.0, 160.0]
        res = client.post("/api/sites/site2/activate")
        assert res.status_code == 200
        assert res.json()["feeder_limit_a"] == 160.0
        assert client.get("/api/health").json()["feeder_limit_a"] == 160.0
        back = client.post("/api/sites/site1/activate")
        assert back.status_code == 200
        assert client.get("/api/health").json()["feeder_limit_a"] == 100.0
    finally:
        app.state.core = prev_core


def test_ocpp_201_security_event_and_transaction_event():
    reset_rate_limiter()
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        with client.websocket_connect("/ocpp/evse-1", subprotocols=["ocpp2.0.1"]) as ws:
            assert ws.accepted_subprotocol == "ocpp2.0.1"
            ws.send_text(
                json.dumps(
                    [
                        2,
                        "sec-1",
                        "SecurityEventNotification",
                        {"type": "TamperDetectionActivated", "techInfo": "Enclosure opened"},
                    ]
                )
            )
            assert json.loads(ws.receive_text()) == [3, "sec-1", {}]
            assert app.state.core.alerts[0].severity == "critical"

            ws.send_text(json.dumps([2, "tx-1", "TransactionEvent", {"eventType": "Started"}]))
            assert json.loads(ws.receive_text())[2]["chargingPriority"] == 0

            ws.send_text(
                json.dumps(
                    [
                        2,
                        "gv-1",
                        "GetVariables",
                        {"getVariableData": [{"component": {"name": "SmartChargingCtrlr"}, "variable": {"name": "MaxCurrentA"}}]},
                    ]
                )
            )
            gv_res = json.loads(ws.receive_text())[2]["getVariableResult"]
            assert gv_res[0]["attributeStatus"] == "Accepted"

            ws.send_text(json.dumps([2, "sc-1", "SignCertificate", {"csr": "MIIBIjANBgkqhkiG9w0BAQEF"}]))
            assert json.loads(ws.receive_text())[2]["status"] == "Accepted"

            ws.send_text(json.dumps([2, "iso-1", "Get15118EVCertificate", {"action": "Install"}]))
            assert json.loads(ws.receive_text())[2]["status"] == "Accepted"

            ws.send_text(json.dumps([2, "auth-1", "Authorize", {"idToken": {"idToken": "DE-GB-0001-9", "type": "eMAID"}}]))
            assert json.loads(ws.receive_text())[2]["idTokenInfo"]["status"] == "Accepted"
    finally:
        app.state.core = prev_core


def test_rbac_bearer_login_and_site_activation(monkeypatch):
    reset_rate_limiter()
    monkeypatch.setenv("GRIDBALANCE_ADMIN_KEY", "adm-secret")
    monkeypatch.setenv("GRIDBALANCE_API_KEY", "op-secret")
    monkeypatch.setenv("GRIDBALANCE_VIEWER_KEY", "view-secret")
    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)

        # Viewer login -> cannot mutate
        v_login = client.post("/api/auth/login", json={"username": "auditor", "api_key": "view-secret"})
        assert v_login.status_code == 200
        v_token = v_login.json()["access_token"]
        assert client.post("/api/tariff/spot", json={"spot_price_tl": 3.5}, headers={"Authorization": f"Bearer {v_token}"}).status_code == 403

        # Operator login -> can control tariff, cannot delete alerts (admin only)
        op_login = client.post("/api/auth/login", json={"username": "op1", "api_key": "op-secret"})
        op_token = op_login.json()["access_token"]
        assert client.post("/api/tariff/spot", json={"spot_price_tl": 3.5}, headers={"Authorization": f"Bearer {op_token}"}).status_code == 200
        assert client.delete("/api/alerts", headers={"Authorization": f"Bearer {op_token}"}).status_code == 403

        # Admin login -> can register and activate site2, then delete alerts
        adm_login = client.post("/api/auth/login", json={"username": "root", "api_key": "adm-secret"})
        adm_token = adm_login.json()["access_token"]
        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {adm_token}"}).json()
        assert me["role"] == "admin"

        assert client.post(
            "/api/sites",
            json={"site_id": "site2", "name": "Substation B", "feeder_limit_a": 150.0, "safety_margin_a": 2.0},
            headers={"Authorization": f"Bearer {adm_token}"},
        ).status_code == 200
        act = client.post("/api/sites/site2/activate", headers={"Authorization": f"Bearer {op_token}"})
        assert act.status_code == 200
        assert app.state.core.active_site_id == "site2"
        assert app.state.core.run_control_cycle().effective_feeder_limit_a == 150.0
        assert client.delete("/api/alerts", headers={"Authorization": f"Bearer {adm_token}"}).status_code == 200

        # Login attempts are rate limited so keys cannot be brute-forced without a cap.
        monkeypatch.setenv("GRIDBALANCE_RATE_LIMIT_RPM", "2")
        reset_rate_limiter()
        app.state.core = ControlCoreState(":memory:")
        for _ in range(2):
            assert client.post("/api/auth/login", json={"api_key": "wrong"}).status_code == 401
        assert client.post("/api/auth/login", json={"api_key": "wrong"}).status_code == 429
    finally:
        app.state.core = prev_core
        reset_rate_limiter()


def test_esp32_firmware_cpp_syntax_and_platformio(tmp_path: Path):
    assert Path("edge_hw/platformio.ini").exists()
    gxx = shutil.which("g++")
    if gxx is None:
        return
    inc = tmp_path / "inc"
    inc.mkdir()
    (inc / "WiFi.h").write_text(
        "#pragma once\n#include <cstdint>\n#include <cmath>\n#include <cstring>\n#include <string>\n"
        "using byte = uint8_t;\nstruct String { std::string s; String(const char* p=\"\"):s(p){} "
        "String operator+(const char* p) const { return String((s+p).c_str()); } "
        "const char* c_str() const { return s.c_str(); } };\n"
        "#define WL_CONNECTED 3\nstruct WiFiClass { void begin(const char*,const char*){} int status(){return 3;} };\n"
        "inline WiFiClass WiFi;\nstruct WiFiClient {};\ninline void delay(unsigned long){}\n"
        "inline unsigned long millis(){return 0;}\ninline void ledcAttach(int,int,int){}\n"
        "inline void ledcWrite(int,uint32_t){}\n"
        "template<typename T> T constrain(T v, T lo, T hi){return v<lo?lo:(v>hi?hi:v);}\n"
        "struct SerialClass { void begin(int){} }; inline SerialClass Serial;\n",
        encoding="utf-8",
    )
    (inc / "PubSubClient.h").write_text(
        "#pragma once\n#include \"WiFi.h\"\nstruct PubSubClient { PubSubClient(WiFiClient&){} "
        "void setServer(const char*,int){} void setCallback(void(*)(char*,byte*,unsigned int)){} "
        "bool connect(const char*,const char*,const char*,const char*,int,bool,const char*){return true;} "
        "void publish(const char*,const char*,bool=false){} void subscribe(const char*,int){} void loop(){} };\n",
        encoding="utf-8",
    )
    (inc / "ArduinoJson.h").write_text(
        "#pragma once\nstruct DeserializationError { enum Code { Ok }; };\n"
        "struct JsonVar { template<typename T> T as() const { return T{}; } void operator=(const char*){} "
        "void operator=(float){} void operator=(int){} void operator=(bool){} };\n"
        "template<int N> struct StaticJsonDocument { bool containsKey(const char*) const { return false; } "
        "JsonVar operator[](const char*) { return JsonVar{}; } };\n"
        "template<int N> DeserializationError::Code deserializeJson(StaticJsonDocument<N>&,const byte*,unsigned int){return DeserializationError::Ok;}\n"
        "template<int N> void serializeJson(StaticJsonDocument<N>&, char* out){ out[0]='\\0'; }\n",
        encoding="utf-8",
    )
    src = tmp_path / "fw.cpp"
    src.write_text(Path("edge_hw/esp32_cp_pwm.ino").read_text(encoding="utf-8"), encoding="utf-8")
    proc = subprocess.run([gxx, "-fsyntax-only", "-std=c++17", f"-I{inc}", str(src)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_real_kaggle_datasets_ingested_and_replayable():
    reset_rate_limiter()
    for fname, expected_len in (("uci_kaggle_24h.json", 12), ("smart_home_24h.json", 24)):
        data = json.loads((Path("data") / fname).read_text(encoding="utf-8"))
        samples = data["samples"]
        assert len(samples) == expected_len
        peak_solar = max(samples, key=lambda s: s["solar_a"])
        assert 9 <= int(peak_solar["hour"][:2]) <= 15

    prev_core = app.state.core
    app.state.core = ControlCoreState(":memory:")
    try:
        client = TestClient(app)
        ds = client.get("/api/datasets").json()
        assert {d["id"] for d in ds["datasets"]} >= {"istanbul_campus", "uci_kaggle_24h", "smart_home_24h"}
        res = client.post("/api/dataset/preset?name=smart_home_24h")
        assert res.status_code == 200
        assert res.json()["count"] == 24
    finally:
        app.state.core = prev_core



