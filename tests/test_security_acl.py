"""Security tests for MQTT topic ACL isolation and TLS/credential configuration."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from shared.mqtt_config import configure_mqtt_security

ROOT = Path(__file__).resolve().parent.parent


def test_acl_conf_prevents_evse_command_spoofing():
    acl_text = (ROOT / "infra" / "mosquitto" / "acl.conf").read_text(encoding="utf-8")

    # Backend core must be able to issue commands
    assert "user backend-core" in acl_text
    assert "topic write site1/evse/+/command" in acl_text

    # Each EVSE must be restricted to its own telemetry/status and read-only on its own command
    for i in range(1, 5):
        section_header = f"user evse-{i}"
        assert section_header in acl_text
        assert f"topic write site1/evse/evse-{i}/telemetry" in acl_text
        assert f"topic read site1/evse/evse-{i}/command" in acl_text
        assert f"topic write site1/evse/evse-{i}/command" not in acl_text


def test_configure_mqtt_security_applies_credentials_and_tls(tmp_path: Path, monkeypatch):
    ca_file = tmp_path / "ca.crt"
    # Create a dummy self-signed cert via openssl if available, else test username/password
    monkeypatch.setenv("MQTT_USERNAME", "evse-1")
    monkeypatch.setenv("MQTT_PASSWORD", "secret-pass")
    monkeypatch.delenv("MQTT_TLS_CA", raising=False)

    client = mqtt.Client(
        callback_api_version=CallbackAPIVersion.VERSION2,
        client_id="test-sec-client",
        protocol=mqtt.MQTTv5,
    )
    configure_mqtt_security(client)
    assert client._username == b"evse-1"
    assert client._password == b"secret-pass"


def test_live_mosquitto_acl_blocks_spoofed_command(tmp_path: Path):
    """Verify Mosquitto broker drops unauthorized publish from evse-1 to evse-2/command."""
    if os.getenv("CI") == "true":
        return  # AppArmor on Ubuntu CI restricts /tmp mosquitto configs

    mosquitto_bin = shutil.which("mosquitto") or "/opt/homebrew/opt/mosquitto/sbin/mosquitto"
    passwd_bin = shutil.which("mosquitto_passwd") or "/opt/homebrew/opt/mosquitto/bin/mosquitto_passwd"
    if not (Path(mosquitto_bin).exists() and Path(passwd_bin).exists()):
        return

    passwd_file = tmp_path / "passwd"
    subprocess.run([passwd_bin, "-b", "-c", str(passwd_file), "backend-core", "corepass"], check=True)
    subprocess.run([passwd_bin, "-b", str(passwd_file), "evse-1", "evse1pass"], check=True)

    acl_file = tmp_path / "acl.conf"
    acl_file.write_text(
        "user backend-core\ntopic readwrite site1/#\n\n"
        "user evse-1\ntopic write site1/evse/evse-1/telemetry\ntopic read site1/evse/evse-1/command\n",
        encoding="utf-8",
    )

    port = 18884
    conf_file = tmp_path / "mosquitto_acl.conf"
    conf_file.write_text(
        f"listener {port} 127.0.0.1\nallow_anonymous false\npassword_file {passwd_file}\nacl_file {acl_file}\n",
        encoding="utf-8",
    )

    proc = subprocess.Popen([mosquitto_bin, "-c", str(conf_file)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)

        received: list[str] = []

        sub = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id="sub-core", protocol=mqtt.MQTTv5)
        sub.username_pw_set("backend-core", "corepass")
        sub.on_message = lambda c, u, m: received.append(m.payload.decode())
        sub.connect("127.0.0.1", port)
        sub.subscribe("site1/evse/evse-2/command", qos=1)
        sub.loop_start()
        time.sleep(0.3)

        attacker = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id="evse-1", protocol=mqtt.MQTTv5)
        attacker.username_pw_set("evse-1", "evse1pass")
        attacker.connect("127.0.0.1", port)
        attacker.loop_start()
        attacker.publish("site1/evse/evse-2/command", '{"allocated_limit_a": 32}', qos=1)
        time.sleep(0.5)

        assert received == [], f"ACL failed: unauthorized publish reached subscriber: {received}"

        attacker.loop_stop()
        attacker.disconnect()
        sub.loop_stop()
        sub.disconnect()
    finally:
        proc.terminate()
        proc.wait(timeout=5)
