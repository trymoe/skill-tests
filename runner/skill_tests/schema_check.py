from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from .paths import SCHEMA, TESTS


class SchemaError(ValueError):
    pass


def load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA / name).read_text(encoding="utf-8"))


def validate(instance: Any, schema: dict[str, Any], path: str = "$") -> None:
    """Minimal JSON Schema checker covering the subset used in this repo."""
    if "const" in schema and instance != schema["const"]:
        raise SchemaError(f"{path}: expected const {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        raise SchemaError(f"{path}: {instance!r} not in enum")
    expected_type = schema.get("type")
    if expected_type:
        if not _type_ok(instance, expected_type):
            raise SchemaError(f"{path}: expected {expected_type}, got {type(instance).__name__}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise SchemaError(f"{path}: shorter than minLength")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            raise SchemaError(f"{path}: longer than maxLength {schema['maxLength']}")
        pattern = schema.get("pattern")
        if pattern:
            import re

            if re.search(pattern, instance) is None:
                raise SchemaError(f"{path}: does not match {pattern}")
    if isinstance(instance, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                raise SchemaError(f"{path}: missing {key}")
        props = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in props:
                validate(value, props[key], f"{path}.{key}")
            elif additional is False:
                raise SchemaError(f"{path}: unexpected property {key}")
            elif isinstance(additional, dict):
                validate(value, additional, f"{path}.{key}")
    if isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            validate(item, schema["items"], f"{path}[{i}]")


def _type_ok(instance: Any, expected: str) -> bool:
    mapping = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "boolean": bool,
    }
    py = mapping[expected]
    if expected == "integer" and isinstance(instance, bool):
        return False
    return isinstance(instance, py)


def validate_skill(data: dict[str, Any]) -> None:
    validate(data, load_schema("skill.schema.json"))
    names = data["requiredChecks"] + data.get("secondaryChecks", [])
    if not data["requiredChecks"] or len(names) != len(set(names)) or "runner" in names:
        raise SchemaError("必须声明关键计分检查，名称不能重复或使用保留名 runner")


def load_skill(directory: Path) -> dict[str, Any]:
    path = directory / "skill.json"
    data = load_json(path)
    validate_skill(data)
    if data["id"] != directory.name:
        raise SchemaError(f"{path}: id {data['id']} does not match directory {directory.name}")
    return data


def skill_url(skill: dict[str, Any]) -> str:
    return f"https://github.com/{skill['repo']}/blob/{skill['commit']}/{skill['skillPath']}"


def validate_result(data: dict[str, Any]) -> None:
    validate(data, load_schema("result.schema.json"))
    meta, value = data["meta"], data["value"]
    try:
        date.fromisoformat(value["testedAt"])
    except ValueError as exc:
        raise SchemaError("testedAt 必须是有效的日历日期") from exc

    skill = load_skill(TESTS / data["id"])
    if (data["version"] != skill["commit"] or data["file"] != skill_url(skill)
            or meta["repo"] != skill["repo"] or meta["skillPath"] != skill["skillPath"]
            or value["kind"] != skill["kind"]):
        raise SchemaError("结果来源、版本或测试类型与 skill.json 不符")

    checks = meta["assertions"]
    names = [c["name"] for c in checks + meta.get("observations", [])]
    if len(names) != len(set(names)):
        raise SchemaError("计分检查与对照项名称不能重复")
    # A runner error may occur before the skill has executed any checks.
    if "runner" in names:
        if (names != ["runner"] or not checks or checks[0]["ok"] or value["status"] != "failed"
                or not checks[0].get("detail", "").strip()):
            raise SchemaError("runner 仅用于单独记录运行失败及原因")
        return

    required = set(skill["requiredChecks"])
    expected = required.union(skill.get("secondaryChecks", []))
    actual = {c["name"] for c in checks}
    if actual != expected:
        raise SchemaError(f"计分检查与预设不符，缺少 {sorted(expected - actual)}，多出 {sorted(actual - expected)}")
    failures = {c["name"] for c in checks if not c["ok"]}
    status = "failed" if failures & required else "partial" if failures else "passed"
    if value["status"] != status:
        raise SchemaError(f"计分检查与状态不符，应为 {status}")
    if status == "partial" and any(not c.get("detail", "").strip() for c in checks if not c["ok"]):
        raise SchemaError("部分通过必须说明每项次要检查的缺项")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
