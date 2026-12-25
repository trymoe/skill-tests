from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .catalog import SkillTest
from .envinfo import collect
from .fetch import skill_root
from .paths import ROOT, WORK


@dataclass
class Assertion:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Outcome:
    status: str
    input: str
    method: str
    expected: str
    observed: str
    limit: str
    coverage: str
    assertions: list[Assertion] = field(default_factory=list)
    observations: list[Assertion] = field(default_factory=list)


class Context:
    def __init__(self, test: SkillTest, *, offline: bool, versions: dict[str, str] | None = None):
        self.offline = offline
        self.root = ROOT
        self.work = WORK / test.id
        self.skill_checkout = skill_root(test)
        self.skill_md = self.skill_checkout / "SKILL.md"
        self.versions = collect() if versions is None else versions.copy()
        if self.work.exists():
            shutil.rmtree(self.work)
        self.work.mkdir(parents=True)

    def python(self) -> str:
        return sys.executable

    def launch_chromium(self, playwright):
        browser = playwright.chromium.launch(headless=True, executable_path=shutil.which("google-chrome"))
        self.versions["chromium"] = browser.version
        return browser

    def run(
        self,
        cmd: list[str],
        *,
        cwd: Path | None = None,
        timeout: int = 120,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            cmd,
            cwd=str(cwd or self.work),
            text=True,
            capture_output=True,
            timeout=timeout,
            # Keep imported modules from writing bytecode into the upstream checkout.
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def observe(self, cmd: list[str], *, cwd: Path | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str]:
        """Record optional tool failures without changing the task grade."""
        try:
            return self.run(cmd, cwd=cwd, timeout=timeout)
        except (subprocess.TimeoutExpired, OSError, UnicodeDecodeError) as exc:
            code = 124 if isinstance(exc, subprocess.TimeoutExpired) else 1
            return subprocess.CompletedProcess(cmd, code, "", f"{type(exc).__name__}: {exc}")

    def sha256(self, path: Path) -> str:
        with path.open("rb") as fh:
            return hashlib.file_digest(fh, "sha256").hexdigest()
