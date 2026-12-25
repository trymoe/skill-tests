from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import traceback
from pathlib import Path

from .catalog import SkillTest, discover
from .context import Context, Outcome
from .envinfo import collect
from .fetch import ensure_fetched
from .paths import RESULTS, ROOT
from .schema_check import validate_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skill_tests", description="TryMoe Skills 可复现测试入口")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="列出已收录测试")

    p_fetch = sub.add_parser("fetch", help="按固定 commit 拉取上游技能")
    p_fetch.add_argument("ids", nargs="*")

    p_run = sub.add_parser("run", help="运行测试并写出标准化结果 JSON")
    p_run.add_argument("ids", nargs="*")
    p_run.add_argument("--offline", action="store_true", help="测试阶段不访问网络；上游须已 fetch")
    p_run.add_argument("--out", default=str(RESULTS), help="结果输出目录")

    p_val = sub.add_parser("validate-results", help="按 JSON Schema 校验结果文件")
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
    for test in tests:
        path = ensure_fetched(test, offline=False)
        print(f"fetched {test.id}: {path}")
    return 0


def cmd_run(ids: list[str], *, offline: bool, out: Path) -> int:
    if offline:
        os.environ["SKILL_TESTS_OFFLINE"] = "1"
    tests = discover(ids or None)
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    bundle = []
    for test in tests:
        result = run_one(test, offline=offline)
        path = out / f"{test.id}.json"
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        bundle.append(result)
        status = result["value"]["status"]
        print(f"{test.id}: {status} -> {path}")
        if status == "failed":
            failed += 1
    summary = {
        "schemaVersion": 1,
        "count": len(bundle),
        "failed": failed,
        "results": [
            {"id": r["id"], "status": r["value"]["status"], "kind": r["value"]["kind"]} for r in bundle
        ],
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


def run_one(test: SkillTest, *, offline: bool) -> dict:
    try:
        ensure_fetched(test, offline=offline)
        ctx = Context(test, offline=offline)
        module = _load_entry(test)
        outcome: Outcome = module.run(ctx)
        result = _to_result(test, ctx, outcome, offline=offline)
        validate_result(result)
        return result
    except Exception as exc:
        versions = collect()
        tb = traceback.format_exc()
        result = {
            "schemaVersion": 1,
            "id": test.id,
            "version": test.commit,
            "file": test.file_url,
            "value": {
                "kind": test.kind,
                "status": "failed",
                "testedAt": __import__("datetime").date.today().isoformat(),
                "environment": (versions.get("os", "") + "；Python " + versions.get("python", ""))[:500],
                "input": "测试未能完成输入准备或运行。",
                "method": "统一入口捕获到未处理异常。",
                "expected": "测试应完整跑完并给出 passed、partial 或 failed 的业务结论。",
                "observed": f"{type(exc).__name__}: {exc}"[:2000],
                "limit": tb[:2000],
            },
            "meta": {
                "repo": test.repo,
                "skillPath": test.skill_path,
                "runner": "skill_tests",
                "offline": offline,
                "assertions": [{"name": "runner", "ok": False, "detail": str(exc)[:500]}],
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
    spec.loader.exec_module(module)
    if not hasattr(module, "run"):
        raise RuntimeError(f"{path} must define run(ctx)")
    return module


def _to_result(test: SkillTest, ctx: Context, outcome: Outcome, *, offline: bool) -> dict:
    value = {
        "kind": test.kind,
        "status": outcome.status,
        "testedAt": ctx.tested_at(),
        "environment": ctx.environment_text(outcome.environment_extra),
        "input": outcome.input[:2000],
        "method": outcome.method[:2000],
        "expected": outcome.expected[:2000],
        "observed": outcome.observed[:2000],
        "limit": outcome.limit[:2000],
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
            "assertions": [
                {"name": a.name, "ok": a.ok, **({"detail": a.detail} if a.detail else {})}
                for a in outcome.assertions
            ],
            "versions": ctx.versions,
        },
    }


def cmd_validate(paths: list[str]) -> int:
    files = [Path(p) for p in paths] if paths else sorted(RESULTS.glob("*.json"))
    files = [p for p in files if p.name != "summary.json"]
    if not files:
        print("no result files", file=sys.stderr)
        return 1
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        validate_result(data)
        print(f"ok {path}")
    return 0
