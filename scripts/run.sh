#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ ! -x .venv/bin/python ]]; then
  echo "run ./scripts/bootstrap.sh first" >&2
  exit 1
fi
export PYTHONPATH="$ROOT/runner${PYTHONPATH:+:$PYTHONPATH}"
exec .venv/bin/python -m skill_tests "$@"
