from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .paths import TESTS
from .schema_check import load_skill, skill_url


@dataclass(frozen=True)
class SkillTest:
    id: str
    repo: str
    commit: str
    skill_path: str
    kind: str
    environment: str
    entry: str
    directory: Path
    file_url: str


def load_one(directory: Path) -> SkillTest:
    data = load_skill(directory)
    return SkillTest(
        id=data["id"],
        repo=data["repo"],
        commit=data["commit"],
        skill_path=data["skillPath"],
        kind=data["kind"],
        environment=data["environment"],
        entry=data["entry"],
        directory=directory,
        file_url=skill_url(data),
    )


def discover(ids: list[str] | None = None) -> list[SkillTest]:
    found: list[SkillTest] = []
    for directory in sorted(p for p in TESTS.iterdir() if p.is_dir() and (p / "skill.json").exists()):
        item = load_one(directory)
        if ids and item.id not in ids:
            continue
        found.append(item)
    if ids:
        missing = [i for i in ids if i not in {x.id for x in found}]
        if missing:
            raise SystemExit(f"unknown skill id(s): {', '.join(missing)}")
    return found
