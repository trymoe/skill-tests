import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from skill_tests import cli, context, envinfo, fetch, schema_check
from skill_tests.catalog import discover
from skill_tests.context import Assertion, Outcome
from skill_tests.paths import ROOT
from skill_tests.schema_check import SchemaError, load_json, validate_result, validate_skill


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.root / "results"
        self.enterContext(patch.object(context, "WORK", self.root / "work"))
        self.enterContext(patch.object(fetch, "CACHE", self.root / "cache"))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.err = self.enterContext(redirect_stderr(io.StringIO()))
        self.test = discover(["pdf"])[0]
        self.skill = load_json(self.test.directory / "skill.json")
        self.checks = [Assertion(name, True) for name in self.skill["requiredChecks"]]

    def test_offline_cache_requires_clean_pinned_checkout(self):
        repo = self.root / "source"
        repo.mkdir()

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

        git("init", "-q")
        (repo / "SKILL.md").write_text("original")
        (repo / "run.py").write_text("original")
        git("add", "SKILL.md", "run.py")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
        test = replace(self.test, commit=git("rev-parse", "HEAD"), skill_path="SKILL.md")
        dest = fetch.cache_dir(test)
        dest.parent.mkdir(parents=True)
        repo.rename(dest)
        self.assertEqual(fetch.ensure_fetched(test, offline=True), dest)
        for name in ("SKILL.md", "run.py", "unexpected.py"):
            with self.subTest(name=name):
                path = dest / name
                path.write_text("changed")
                with self.assertRaisesRegex(RuntimeError, "缓存"):
                    fetch.ensure_fetched(test, offline=True)
                if name == "unexpected.py":
                    path.unlink()
                else:
                    path.write_text("original")
                self.assertEqual(fetch.ensure_fetched(test, offline=True), dest)
        (dest / ".git").rename(self.root / "saved-git")
        (dest / ".skill-tests-commit").write_text(test.commit)
        with self.assertRaises(RuntimeError):
            fetch.ensure_fetched(test, offline=True)

    def test_fetch_continues_after_one_failure(self):
        with patch.object(cli, "ensure_fetched", side_effect=[self.root, RuntimeError("missing"), self.root]) as get:
            self.assertEqual(cli.cmd_fetch(["docx", "pdf", "xlsx"]), 1)
        self.assertEqual([call.args[0].id for call in get.call_args_list], ["docx", "pdf", "xlsx"])
        self.assertIn("fetch pdf failed", self.err.getvalue())

    def test_environment_lists_each_direct_dependency_once(self):
        requirements = ROOT / "environments/python/requirements.in"
        packages = dict(line.split("==") for line in requirements.read_text().splitlines() if line)
        self.assertCountEqual(envinfo.summarize(packages).split("；"),
                              [f"{name} {version}" for name, version in packages.items()])

    def test_length_boundaries_before_serialization(self):
        with (
            patch.object(cli, "ensure_fetched"),
            patch.object(context, "collect") as collect,
            patch.object(cli, "_load_entry") as entry,
        ):
            for field, maximum in [("environment", 500), ("input", 2000), ("method", 2000),
                                   ("expected", 2000), ("observed", 2000), ("limit", 2000)]:
                for size in (maximum - 1, maximum, maximum + 1):
                    with self.subTest(field=field, size=size):
                        outcome = Outcome("passed", "a", "b", "c", "d", "e", "长度边界", self.checks)
                        collect.return_value = {"os": "测" * size if field == "environment" else "test"}
                        if field != "environment":
                            setattr(outcome, field, "测" * size)
                        entry.return_value.run.return_value = outcome
                        value = cli.run_one(self.test, offline=True)["value"]
                        if size > maximum:
                            self.assertEqual(value["status"], "failed")
                            self.assertIn(f"$.value.{field}", value["observed"])
                        else:
                            self.assertEqual(value["status"], "passed")
                            self.assertEqual(len(value[field]), size)

    def test_only_scored_checks_gate_pass_and_coverage_reaches_summary(self):
        outcome = Outcome("passed", "a", "b", "c", "d", "e", "校验交付物",
                          assertions=self.checks, observations=[Assertion("raw", False)])
        with (
            patch.object(cli, "ensure_fetched"),
            patch.object(cli, "collect", return_value={"os": "test"}),
            patch.object(cli, "_load_entry") as entry,
        ):
            entry.return_value.run.return_value = outcome
            self.assertEqual(cli.cmd_run([self.test.id], offline=True, out=self.out), 0)
        result = load_json(self.out / f"{self.test.id}.json")
        self.assertEqual(result["value"]["status"], "passed")
        self.assertEqual(result["meta"]["observations"], [{"name": "raw", "ok": False}])
        self.assertEqual(load_json(self.out / "summary.json")["results"][0]["coverage"], outcome.coverage)
        meta = result["meta"]
        original = meta["assertions"]
        for legacy in (False, True):
            if legacy:
                del meta["coverage"]
            meta["assertions"] = original
            validate_result(result)
            for checks in ([], original[:1], original[:1] * len(original),
                           [*original[:-1], dict(original[-1], ok=False)]):
                with self.subTest(legacy=legacy, checks=checks):
                    meta["assertions"] = checks
                    with self.assertRaisesRegex(SchemaError, "计分检查"):
                        validate_result(result)

    def sample_result(self):
        outcome = Outcome("passed", "a", "b", "c", "d", "e", "验证 CSV", self.checks)
        ctx = context.Context(self.test, offline=True, versions={"os": "test"})
        return cli._to_result(self.test, ctx, outcome, offline=True)

    def test_sources_and_dates_checked_against_pinned_skill(self):
        data = self.sample_result()
        validate_result(data)
        for obj, key, bad in [
            (data, "version", "a" * 40), (data, "file", "https://example.org/SKILL.md"),
            (data["meta"], "repo", "other/repo"), (data["meta"], "skillPath", "other/SKILL.md"),
            (data["value"], "kind", "exercise"), (data["value"], "testedAt", "2026-02-31"),
            (data["meta"]["assertions"][0], "name", ""),
        ]:
            with self.subTest(field=key), patch.dict(obj, {key: bad}), self.assertRaises(SchemaError):
                validate_result(data)
        data["file"] = data["file"].replace(data["version"], "a" * 40)
        data["version"] = "a" * 40
        with self.assertRaises(SchemaError):
            validate_result(data)

    def test_partial_needs_all_critical_checks_and_a_documented_secondary_failure(self):
        data = self.sample_result()
        data["value"]["status"] = "partial"
        meta = data["meta"]
        checks = meta["assertions"]
        for invalid in ([], checks, [dict(c, ok=False) for c in checks], [*checks[:-1], dict(checks[-1], ok=False)]):
            with patch.dict(meta, assertions=invalid), self.assertRaises(SchemaError):
                validate_result(data)
        with patch.object(schema_check, "load_skill", return_value=dict(self.skill, secondaryChecks=["extra"])):
            checks.append({"name": "extra", "ok": False})
            with self.assertRaisesRegex(SchemaError, "缺项"):
                validate_result(data)
            checks[-1]["detail"] = "缺次要交付物"
            validate_result(data)
            checks[0]["ok"] = False
            with self.assertRaisesRegex(SchemaError, "failed"):
                validate_result(data)
            data["value"]["status"] = "failed"
            validate_result(data)

    def test_scored_checks_are_unique_and_cannot_move_to_observations(self):
        data = self.sample_result()
        meta = data["meta"]
        meta["observations"] = [meta["assertions"][0]]
        with self.assertRaisesRegex(SchemaError, "重复"):
            validate_result(data)
        meta["assertions"].pop(0)
        with self.assertRaisesRegex(SchemaError, "缺少"):
            validate_result(data)
        for extra in ({"requiredChecks": []}, {"requiredChecks": ["runner"]},
                      {"secondaryChecks": self.skill["requiredChecks"][:1]}):
            with self.assertRaises(SchemaError):
                validate_skill({**self.skill, **extra})

    def test_runner_failure_needs_a_reason_and_cannot_be_an_observation(self):
        data = self.sample_result()
        error = {"name": "runner", "ok": False}
        with patch.dict(data["meta"], observations=[error]), self.assertRaisesRegex(SchemaError, "runner"):
            validate_result(data)
        data["value"]["status"] = "failed"
        data["meta"]["assertions"] = [error]
        with self.assertRaisesRegex(SchemaError, "runner"):
            validate_result(data)
        error["detail"] = "missing upstream files"
        validate_result(data)

    def test_versions_collected_once_per_batch_and_isolated(self):
        with (
            patch.object(cli, "collect", return_value={"os": "test"}) as collect,
            patch.object(cli, "ensure_fetched", side_effect=[None, RuntimeError("missing")]),
            patch.object(cli, "_load_entry") as entry,
        ):
            def run(ctx):
                ctx.versions["chromium"] = "140"
                return Outcome("passed", "a", "b", "c", "d", "e", "范围", self.checks)
            entry.return_value.run.side_effect = run
            self.assertEqual(cli.cmd_run(["pdf", "xlsx"], offline=True, out=self.out), 1)
            collect.assert_called_once_with()
        self.assertIn("chromium", load_json(self.out / "pdf.json")["meta"]["versions"])
        self.assertNotIn("chromium", load_json(self.out / "xlsx.json")["meta"]["versions"])

    def test_only_optional_commands_tolerate_timeout_or_launch_failure(self):
        ctx = context.Context(self.test, offline=True, versions={})
        for exc in (subprocess.TimeoutExpired(["tool"], 1), FileNotFoundError("tool"),
                    UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid output")):
            with patch.object(subprocess, "run", side_effect=exc):
                result = ctx.observe(["tool"])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(type(exc).__name__, result.stderr)
                with self.assertRaises(type(exc)):
                    ctx.run(["tool"])

    def test_subset_preserves_directory_summary_and_detects_drift(self):
        with patch.object(cli, "collect", return_value={"os": "test"}):
            self.assertEqual(cli.cmd_run(["pdf", "xlsx"], offline=True, out=self.out), 1)
            self.assertEqual(cli.cmd_run(["xlsx"], offline=True, out=self.out), 1)
        summary = self.out / "summary.json"
        data = load_json(summary)
        self.assertEqual((data["count"], data["failed"]), (2, 2))
        self.assertEqual([r["id"] for r in data["results"]], ["pdf", "xlsx"])
        self.assertEqual(cli.cmd_validate([str(summary)]), 0)
        for key, wrong in (("count", 0), ("failed", 0), ("results", []), ("schemaVersion", True)):
            with self.subTest(key=key):
                summary.write_text(json.dumps({**data, key: wrong}))
                self.assertEqual(cli.cmd_validate([str(p) for p in self.out.glob("*.json")]), 1)
        summary.write_text(json.dumps(data))
        (self.out / "pdf.json").unlink()
        self.assertEqual(cli.cmd_validate([str(summary)]), 1)

    def test_wrong_filename_rejected_even_without_summary(self):
        with patch.object(cli, "collect", return_value={"os": "test"}):
            cli.cmd_run(["pdf"], offline=True, out=self.out)
        renamed = self.out / "xlsx.json"
        (self.out / "pdf.json").rename(renamed)
        self.assertEqual(cli.cmd_validate([str(renamed)]), 1)

    def test_summary_id_cannot_overwrite_the_index(self):
        data = load_json(self.test.directory / "skill.json")
        validate_skill({**data, "id": "summary-test"})
        with self.assertRaises(SchemaError):
            validate_skill({**data, "id": "summary"})
