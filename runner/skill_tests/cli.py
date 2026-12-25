from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import traceback
from pathlib import Path

from .catalog import SkillTest, discover
from .context import Assertion, Context, Outcome
from .envinfo import collect, summarize, today
from .fetch import ensure_fetched
from .paths import RESULTS
from .schema_check import load_json, validate_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skill_tests", description="TryMoe Skills 可复现测试入口")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="列出已收录测试")

    p_fetch = sub.add_parser("fetch", help="按固定 commit 拉取上游技能")
    p_fetch.add_argument("ids", nargs="*")

    p_run = sub.add_parser("run", help="运行测试并写出标准化结果 JSON")
    p_run.add_argument("ids", nargs="*")
    p_run.add_argument("--offline", action="store_true", help="仅使用已验证的上游缓存，浏览器离线运行。子进程网络需另行隔离")
    p_run.add_argument("--out", default=str(RESULTS), help="结果输出目录")

    p_val = sub.add_parser("validate-results", help="校验单项结果，遇到 summary.json 时核对同目录的全部结果")
    p_val.add_argument("paths", nargs="*")

    args = parser.parse_args(argv)
    if args.cmd == "list":
        return cmd_list()
    if args.cmd == "fetch":
        return cmd_fetch(args.ids)
    if args.cmd == "run":
        return cmd_run(args.ids, offline=args.offline, out=Path(args.out))
    if args.cmd == "validate-results":
        return cmd_validate(args.paths)
    return 2


def cmd_list() -> int:
    for test in discover():
        print(f"{test.id}\t{test.kind}\t{test.environment}\t{test.repo}@{test.commit[:12]}\t{test.skill_path}")
    return 0


def cmd_fetch(ids: list[str]) -> int:
    tests = discover(ids or None)
    failed = False
    for test in tests:
        try:
            path = ensure_fetched(test, offline=False)
        except (OSError, RuntimeError) as exc:
            failed = True
            print(f"fetch {test.id} failed: {exc}", file=sys.stderr)
            continue
        print(f"fetched {test.id}: {path}")
    return int(failed)


def _read_result(path: Path) -> dict:
    data = load_json(path)
    validate_result(data)
    if path.stem != data["id"]:
        raise ValueError(f"{path}: 文件名与结果 id 不符")
    return data


def _directory_summary(out: Path) -> dict:
    rows = []
    for path in sorted(out.glob("*.json")):
        if path.name == "summary.json":
            continue
        data = _read_result(path)
        value = data["value"]
        row = {"id": data["id"], "status": value["status"], "kind": value["kind"]}
        if "coverage" in data["meta"]:
            row["coverage"] = data["meta"]["coverage"]
        rows.append(row)
    return {
        "schemaVersion": 1,
        "count": len(rows),
        "failed": sum(row["status"] == "failed" for row in rows),
        "results": rows,
    }


def cmd_run(ids: list[str], *, offline: bool, out: Path) -> int:
    tests = discover(ids or None)
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    versions = collect()
    for test in tests:
        result = run_one(test, offline=offline, versions=versions)
        path = out / f"{test.id}.json"
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        status = result["value"]["status"]
        print(f"{test.id}: {status} -> {path}")
        if status == "failed":
            failed += 1
    summary = _directory_summary(out)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


def run_one(test: SkillTest, *, offline: bool, versions: dict[str, str] | None = None) -> dict:
    ctx = None
    try:
        ensure_fetched(test, offline=offline)
        ctx = Context(test, offline=offline, versions=versions)
        module = _load_entry(test)
        outcome: Outcome = module.run(ctx)
        result = _to_result(test, ctx, outcome, offline=offline)
        validate_result(result)
        return result
    except Exception as exc:
        if ctx is not None:
            versions = ctx.versions
        elif versions is None:
            versions = collect()
        reason = f"{type(exc).__name__}: {exc}"
        result = {
            "schemaVersion": 1,
            "id": test.id,
            "version": test.commit,
            "file": test.file_url,
            "value": {
                "kind": test.kind,
                "status": "failed",
                "testedAt": today(),
                "environment": (versions.get("os", "") + "；Python " + versions.get("python", ""))[:500],
                "input": "测试未能完成输入准备、运行或结果校验。",
                "method": "统一入口在准备、执行或校验结果时捕获异常。",
                "expected": "测试应完整跑完并给出 passed、partial 或 failed 的业务结论。",
                "observed": reason[:2000],
                "limit": traceback.format_exc()[:2000],
            },
            "meta": {
                "repo": test.repo,
                "skillPath": test.skill_path,
                "runner": "skill_tests",
                "offline": offline,
                "assertions": [{"name": "runner", "ok": False, "detail": reason[:500]}],
                "versions": versions,
            },
        }
        validate_result(result)
        return result


def _load_entry(test: SkillTest):
    path = test.directory / test.entry
    spec = importlib.util.spec_from_file_location(f"skill_test_{test.id.replace('-', '_')}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(test.directory))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    if not hasattr(module, "run"):
        raise RuntimeError(f"{path} must define run(ctx)")
    return module


def _checks(items: list[Assertion]) -> list[dict]:
    return [
        {"name": a.name, "ok": a.ok, **({"detail": a.detail} if a.detail else {})}
        for a in items
    ]


def _to_result(test: SkillTest, ctx: Context, outcome: Outcome, *, offline: bool) -> dict:
    value = {
        "kind": test.kind,
        "status": outcome.status,
        "testedAt": today(),
        "environment": summarize(ctx.versions),
        "input": outcome.input,
        "method": outcome.method,
        "expected": outcome.expected,
        "observed": outcome.observed,
        "limit": outcome.limit,
    }
    return {
        "schemaVersion": 1,
        "id": test.id,
        "version": test.commit,
        "file": test.file_url,
        "value": value,
        "meta": {
            "repo": test.repo,
            "skillPath": test.skill_path,
            "runner": "skill_tests",
            "offline": offline,
            "assertions": _checks(outcome.assertions),
            "coverage": outcome.coverage,
            **({"observations": _checks(outcome.observations)} if outcome.observations else {}),
            "versions": ctx.versions,
        },
    }


def cmd_validate(paths: list[str]) -> int:
    files = [Path(p) for p in paths] if paths else sorted(RESULTS.glob("*.json"))
    if not files:
        print("no result files", file=sys.stderr)
        return 1
    for path in files:
        try:
            if path.name == "summary.json":
                data = load_json(path)
                expected = _directory_summary(path.parent)
                if not expected["count"] or data != expected or any(
                    type(data[k]) is not int for k in ("schemaVersion", "count", "failed")
                ):
                    raise ValueError("汇总与同目录单项结果不一致")
            else:
                _read_result(path)
        except (OSError, ValueError) as exc:
            print(f"{path}: {exc}", file=sys.stderr)
            return 1
        print(f"ok {path}")
    return 0
