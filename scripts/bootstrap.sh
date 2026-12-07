#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

for cmd in node npm python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Missing required command: $cmd" >&2
    exit 1
  fi
done

echo "[1/4] Installing Feishu CLI package..."
npm install --no-fund --no-audit

echo "[2/4] Preparing Python environment..."
if [ ! -x ".venv/bin/python" ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -e . --no-deps --disable-pip-version-check

echo "[3/4] Preparing local configuration..."
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env. Fill OPENCODE_GO_API_KEY before processing records."
fi
if [ ! -f "config/local.json" ]; then
  cp config/example.json config/local.json
  echo "Created config/local.json. Replace the Base token, table id, and field names."
fi

echo "[4/4] Connecting Feishu CLI..."
.venv/bin/personal-ai-os connect

echo
echo "Setup complete. Next:"
echo "  .venv/bin/personal-ai-os doctor"
echo "  .venv/bin/personal-ai-os sync --config config/local.json --dry-run"
echo "  .venv/bin/personal-ai-os sync --config config/local.json"