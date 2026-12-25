from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .catalog import SkillTest
from .paths import CACHE


def cache_dir(test: SkillTest) -> Path:
    owner, name = test.repo.split("/", 1)
    return CACHE / f"{owner}__{name}" / test.commit


def skill_root(test: SkillTest) -> Path:
    root = cache_dir(test)
    rel = test.skill_dir_rel
    return root if not rel else root / rel


def _verified(dest: Path, test: SkillTest) -> bool:
    if not (dest / ".git").is_dir() or not (dest / test.skill_path).is_file():
        return False
    # Do not refresh the index: offline runs may mount the checkout read-only.
    git = ["git", "--no-optional-locks", "-c", f"safe.directory={dest}"]
    head = subprocess.run([*git, "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True)
    if head.returncode or head.stdout.strip() != test.commit:
        return False
    status = subprocess.run(
        [*git, "status", "--porcelain", "--untracked-files=all", "--ignored"],
        cwd=dest, capture_output=True,
    )
    return status.returncode == 0 and not status.stdout


def ensure_fetched(test: SkillTest, *, offline: bool) -> Path:
    dest = cache_dir(test)
    if _verified(dest, test):
        return dest
    if offline:
        raise RuntimeError(
            f"{test.id}: 上游缓存缺失或校验失败 {test.repo}@{test.commit}，请重新运行 fetch"
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://github.com/{test.repo}.git"
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    with tempfile.TemporaryDirectory(dir=dest.parent) as staging:
        tmp = Path(staging) / "checkout"
        tmp.mkdir()
        _run(["git", "init"], cwd=tmp, env=env)
        _run(["git", "remote", "add", "origin", url], cwd=tmp, env=env)
        _run(["git", "fetch", "--depth", "1", "origin", test.commit], cwd=tmp, env=env)
        _run(["git", "checkout", "--detach", "FETCH_HEAD"], cwd=tmp, env=env)
        if not _verified(tmp, test):
            raise RuntimeError(f"{test.id}: 无法验证 {test.skill_path} @ {test.commit}")
        if dest.exists():
            shutil.rmtree(dest)
        tmp.rename(dest)
    return dest


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc
