from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .catalog import SkillTest
from .envinfo import collect, summarize, today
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
    environment_extra: list[str] = field(default_factory=list)
    observations: list[Assertion] = field(default_factory=list)


class Context:
    def __init__(self, test: SkillTest, *, offline: bool):
        self.test = test
        self.offline = offline
        self.root = ROOT
        self.work = WORK / test.id
        self.skill_checkout = skill_root(test)
        self.skill_md = self.skill_checkout / "SKILL.md"
        self.versions = collect()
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
        check: bool = False,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        merged = os.environ.copy()
        # Imported upstream modules must not leave bytecode in the pinned checkout.
        merged["PYTHONDONTWRITEBYTECODE"] = "1"
        if env:
            merged.update(env)
        proc = subprocess.run(
            cmd,
            cwd=str(cwd or self.work),
            text=True,
            capture_output=True,
            timeout=timeout,
            env=merged,
        )
        if check and proc.returncode != 0:
            raise RuntimeError(
                f"{' '.join(cmd)} failed ({proc.returncode})\n{proc.stdout}\n{proc.stderr}"
            )
        return proc

    def sha256(self, path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    def environment_text(self, extra: list[str] | None = None) -> str:
        return summarize(self.versions, extra)

    def tested_at(self) -> str:
        return today()
