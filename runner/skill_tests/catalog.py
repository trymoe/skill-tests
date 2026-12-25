from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .paths import TESTS
from .schema_check import validate_skill


@dataclass(frozen=True)
class SkillTest:
    id: str
    title: str
    repo: str
    commit: str
    skill_path: str
    kind: str
    environment: str
    entry: str
    directory: Path
    prompt: str = ""
    check: str = ""
    notes: str = ""

    @property
    def file_url(self) -> str:
        return f"https://github.com/{self.repo}/blob/{self.commit}/{self.skill_path}"

    @property
    def skill_dir_rel(self) -> str:
        path = Path(self.skill_path)
        return "" if path.name == "SKILL.md" and path.parent == Path(".") else str(path.parent)


def load_one(directory: Path) -> SkillTest:
    meta_path = directory / "skill.json"
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    validate_skill(data)
    if data["id"] != directory.name:
        raise ValueError(f"{meta_path}: id {data['id']} does not match directory {directory.name}")
    return SkillTest(
        id=data["id"],
        title=data["title"],
        repo=data["repo"],
        commit=data["commit"],
        skill_path=data["skillPath"],
        kind=data["kind"],
        environment=data["environment"],
        entry=data["entry"],
        directory=directory,
        prompt=data.get("prompt", ""),
        check=data.get("check", ""),
        notes=data.get("notes", ""),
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
