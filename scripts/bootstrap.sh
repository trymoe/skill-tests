#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null; then
  echo "python3 is required" >&2
  exit 1
fi

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r environments/python/requirements.lock

if [[ -f environments/node/package-lock.json ]]; then
  (cd environments/node && npm ci)
fi

echo "bootstrap complete"
echo "system packages still required for office/browser tests:"
echo "  libreoffice poppler-utils pandoc fonts-noto-cjk google-chrome-or-chromium"
