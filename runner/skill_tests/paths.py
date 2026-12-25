from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"
SCHEMA = ROOT / "schema"
CACHE = ROOT / ".cache" / "upstream"
WORK = ROOT / ".work"
RESULTS = ROOT / "results"
