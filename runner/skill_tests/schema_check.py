from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .paths import SCHEMA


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
        "number": (int, float),
    }
    py = mapping[expected]
    if expected == "integer" and isinstance(instance, bool):
        return False
    if expected == "number" and isinstance(instance, bool):
        return False
    return isinstance(instance, py)


def validate_skill(data: dict[str, Any]) -> None:
    validate(data, load_schema("skill.schema.json"))


def validate_result(data: dict[str, Any]) -> None:
    validate(data, load_schema("result.schema.json"))
    meta = data["meta"]
    if "coverage" in meta and data["value"]["status"] == "passed":
        if not meta["assertions"] or not all(a["ok"] for a in meta["assertions"]):
            raise SchemaError("passed 需要有计分检查且全部通过")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
