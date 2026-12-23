#!/bin/sh
# Entrypoint for the prom/alertmanager container in the monitoring overlay.
#
# Alertmanager has no native environment expansion, so this script renders the
# mounted template (/etc/alertmanager/alertmanager.yml) into a writable file:
#   - with a Slack webhook URL: substitutes the webhook and channel placeholders
#   - without a webhook URL: drops the fenced slack_configs block, leaving an
#     empty receiver so alerts stay visible in the Alertmanager UI only
# Pass `check-config` as the first argument to validate the rendered file with
# amtool instead of starting the server (used by CI).
set -eu

TEMPLATE="${ALERTMANAGER_TEMPLATE:-/etc/alertmanager/alertmanager.yml}"
RENDERED="${ALERTMANAGER_RENDERED:-/tmp/alertmanager.resolved.yml}"
WEBHOOK="${GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL:-}"
CHANNEL="${GRIDBALANCE_ALERT_SLACK_CHANNEL:-#gridbalance-alerts}"

escape() {
  printf '%s' "$1" | sed -e 's/[\\&|"]/\\&/g'
}

if [ -n "$WEBHOOK" ]; then
  sed \
    -e "s|\${GRIDBALANCE_ALERT_SLACK_WEBHOOK_URL}|$(escape "$WEBHOOK")|g" \
    -e "s|\${GRIDBALANCE_ALERT_SLACK_CHANNEL}|$(escape "$CHANNEL")|g" \
    "$TEMPLATE" > "$RENDERED"
else
  # SLACK_CONFIG_START and SLACK_CONFIG_END fence the optional Slack receiver.
  sed '/# SLACK_CONFIG_START/,/# SLACK_CONFIG_END/d' "$TEMPLATE" > "$RENDERED"
fi

if [ "${1:-}" = "check-config" ]; then
  exec amtool check-config "$RENDERED"
fi
exec /bin/alertmanager --config.file="$RENDERED" --storage.path=/alertmanager "$@"
