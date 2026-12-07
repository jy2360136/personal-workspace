#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/personal-ai-os-bot}"
CONFIG_DIR="${CONFIG_DIR:-/etc/personal-ai-os-bot}"
SERVICE_NAME="${SERVICE_NAME:-personal-ai-os-bot}"
SERVICE_USER="${SERVICE_USER:-personalaios}"
PACKAGE_PATH="${1:?package path is required}"
CONFIG_PATH="${2:?config path is required}"
ENV_PATH="${3:?env path is required}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "/home/$SERVICE_USER" --shell /bin/bash "$SERVICE_USER"
fi

systemctl stop "$SERVICE_NAME" 2>/dev/null || true
mkdir -p "$INSTALL_DIR" "$CONFIG_DIR"
tar -xzf "$PACKAGE_PATH" -C "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR/logs" "$INSTALL_DIR/config" "$INSTALL_DIR/tmp"
chown -R root:root "$INSTALL_DIR/backend" "$INSTALL_DIR/scripts" "$INSTALL_DIR/pyproject.toml" "$INSTALL_DIR/package.json" "$INSTALL_DIR/package-lock.json" 2>/dev/null || true
chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR/logs" "$INSTALL_DIR/config" "$INSTALL_DIR/tmp"

cd "$INSTALL_DIR"
npm ci --omit=dev --no-fund --no-audit
if command -v python3.11 >/dev/null 2>&1; then
  PYTHON_BIN=python3.11
else
  PYTHON_BIN=python3
fi
"$PYTHON_BIN" -m venv .venv
.venv/bin/python -m pip install --upgrade pip --disable-pip-version-check
.venv/bin/python -m pip install -e . --no-deps
.venv/bin/python -m pip install httpx tzdata --disable-pip-version-check

install -o root -g "$SERVICE_USER" -m 640 "$CONFIG_PATH" "$CONFIG_DIR/config.local.json"
tr -d '\r' < "$ENV_PATH" > "$CONFIG_DIR/bot.env"
chown root:"$SERVICE_USER" "$CONFIG_DIR/bot.env"
chmod 640 "$CONFIG_DIR/bot.env"
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" -m 700 "/home/$SERVICE_USER/.lark-cli"

FEISHU_APP_ID="$(grep -E '^FEISHU_APP_ID=' "$ENV_PATH" | tail -n 1 | cut -d= -f2- | tr -d '\r' || true)"
FEISHU_APP_SECRET="$(grep -E '^FEISHU_APP_SECRET=' "$ENV_PATH" | tail -n 1 | cut -d= -f2- | tr -d '\r' || true)"
if [ -z "$FEISHU_APP_ID" ] || [ -z "$FEISHU_APP_SECRET" ]; then
  echo "FEISHU_APP_ID or FEISHU_APP_SECRET is missing; cannot configure bot credentials." >&2
  exit 1
fi
printf '%s\n' "$FEISHU_APP_SECRET" | runuser -u "$SERVICE_USER" -- env HOME="/home/$SERVICE_USER" \
  node "$INSTALL_DIR/node_modules/@larksuite/cli/scripts/run.js" config init \
  --app-id "$FEISHU_APP_ID" --app-secret-stdin --brand feishu --lang zh
unset FEISHU_APP_SECRET

runuser -u "$SERVICE_USER" -- env HOME="/home/$SERVICE_USER" \
  node "$INSTALL_DIR/node_modules/@larksuite/cli/scripts/run.js" auth status --json >/tmp/personal-ai-os-bot-auth-status.json
if ! grep -q '"bot"' /tmp/personal-ai-os-bot-auth-status.json; then
  cat /tmp/personal-ai-os-bot-auth-status.json >&2
  rm -f /tmp/personal-ai-os-bot-auth-status.json
  exit 1
fi
rm -f /tmp/personal-ai-os-bot-auth-status.json

install -o root -g root -m 644 "$SCRIPT_DIR/personal-ai-os-bot.service" "/etc/systemd/system/$SERVICE_NAME.service"
systemctl daemon-reload
systemctl enable --now "$SERVICE_NAME"
sleep 3
systemctl --no-pager --full status "$SERVICE_NAME"

