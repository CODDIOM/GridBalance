#!/usr/bin/env bash
set -euo pipefail

INFRA_DIR="$(cd "$(dirname "$0")" && pwd)"
CERT_DIR="$INFRA_DIR/certs"
PASSWD_FILE="$INFRA_DIR/passwd"
mkdir -p "$CERT_DIR"

echo "Generating self-signed CA and broker TLS certificates in $CERT_DIR..."
openssl req -new -x509 -days 365 -extensions v3_ca -nodes \
  -keyout "$CERT_DIR/ca.key" -out "$CERT_DIR/ca.crt" \
  -subj "/CN=GridBalance-IoT-CA"

openssl genrsa -out "$CERT_DIR/server.key" 2048
openssl req -new -key "$CERT_DIR/server.key" -out "$CERT_DIR/server.csr" \
  -subj "/CN=localhost"
openssl x509 -req -in "$CERT_DIR/server.csr" -CA "$CERT_DIR/ca.crt" \
  -CAkey "$CERT_DIR/ca.key" -CAcreateserial -out "$CERT_DIR/server.crt" -days 365

if command -v mosquitto_passwd >/dev/null 2>&1; then
  echo "Generating per-device Mosquitto password file..."
  mosquitto_passwd -b -c "$PASSWD_FILE" backend-core "gridbalance-core-pass"
  mosquitto_passwd -b "$PASSWD_FILE" meter-1 "gridbalance-meter-pass"
  for i in 1 2 3 4; do
    mosquitto_passwd -b "$PASSWD_FILE" "evse-$i" "gridbalance-evse-$i-pass"
  done
else
  echo "Warning: mosquitto_passwd not found; skipping password file generation."
fi

echo "Done! Certificates and credentials created."
