"""Shared MQTT v5 authentication and TLS 1.3 configuration helper."""

from __future__ import annotations

import os
import ssl
from typing import Optional

import paho.mqtt.client as mqtt


def configure_mqtt_security(
    client: mqtt.Client,
    default_username: Optional[str] = None,
    default_password: Optional[str] = None,
) -> None:
    """Apply optional username/password and TLS 1.3 CA configuration from env vars."""
    username = os.getenv("MQTT_USERNAME", default_username)
    password = os.getenv("MQTT_PASSWORD", default_password)
    if username and password:
        client.username_pw_set(username, password)

    tls_ca = os.getenv("MQTT_TLS_CA")
    if tls_ca and os.path.exists(tls_ca):
        client.tls_set(ca_certs=tls_ca, tls_version=ssl.PROTOCOL_TLS_CLIENT)
