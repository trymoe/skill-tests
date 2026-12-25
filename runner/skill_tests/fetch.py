from __future__ import annotations

import os
import shutil
import subprocess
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


def ensure_fetched(test: SkillTest, *, offline: bool) -> Path:
    dest = cache_dir(test)
    marker = dest / ".skill-tests-commit"
    skill_md = dest / test.skill_path
    if marker.exists() and skill_md.exists() and marker.read_text(encoding="utf-8").strip() == test.commit:
        return dest
    if offline:
        raise RuntimeError(
            f"{test.id}: 离线模式需要已缓存的上游 {test.repo}@{test.commit}，请先运行 fetch"
        )
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f".tmp-{test.commit}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    url = f"https://github.com/{test.repo}.git"
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    _run(["git", "init"], cwd=tmp, env=env)
    _run(["git", "remote", "add", "origin", url], cwd=tmp, env=env)
    _run(["git", "fetch", "--depth", "1", "origin", test.commit], cwd=tmp, env=env)
    _run(["git", "checkout", "--detach", "FETCH_HEAD"], cwd=tmp, env=env)
    head = _run(["git", "rev-parse", "HEAD"], cwd=tmp, env=env).stdout.strip()
    if head != test.commit:
        shutil.rmtree(tmp)
        raise RuntimeError(f"{test.id}: checked out {head}, expected {test.commit}")
    if not (tmp / test.skill_path).is_file():
        shutil.rmtree(tmp)
        raise RuntimeError(f"{test.id}: {test.skill_path} missing at {test.commit}")
    tmp.rename(dest)
    marker.write_text(test.commit + "\n", encoding="utf-8")
    git_dir = dest / ".git"
    if git_dir.exists():
        shutil.rmtree(git_dir)
    return dest


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc
