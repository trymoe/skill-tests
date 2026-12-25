import csv
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

from tests.pdf import run as pdf
from tests.reconciliation import run as reconciliation


class PdfTest(unittest.TestCase):
    def setUp(self):
        self.tables = deepcopy(pdf.TRUTH)
        self.tables[4][2][1] = None
        self.tables[5][2][3] = ""

    def extract(self, smudges=None):
        raw = [{"page": page, "table": data} for page, data in self.tables.items()]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            ctx = Mock(work=work, skill_checkout=work)
            ctx.run.return_value = Mock(returncode=0, stdout="", stderr="")
            with (
                patch.object(pdf, "_generate"),
                patch.object(pdf, "_extract", return_value=raw),
                patch.object(pdf, "_smudged_cells", return_value={(5, 2)} if smudges is None else smudges),
            ):
                outcome = pdf.run(ctx)
            with (work / "expenses.csv").open(encoding="utf-8") as f:
                return outcome, list(csv.reader(f))

    def test_wrong_visible_cell_fails_without_copying_answers(self):
        for row, column, wrong in [(0, 1, "BAD HEADER"), (1, 0, "2026-10-01"), (1, 1, "酒店"), (1, 2, "BAD ITEM"), (1, 3, "9999.99")]:
            with self.subTest(row=row, column=column):
                original = self.tables[3][row][column]
                self.tables[3][row][column] = wrong
                outcome, rows = self.extract()
                self.assertEqual(outcome.status, "failed")
                if row:
                    self.assertEqual(rows[row][column + 1], wrong)
                self.tables[3][row][column] = original

    def test_corrected_output_keeps_raw_diagnostics(self):
        clean, _ = self.extract()
        self.assertEqual(clean.status, "passed")
        self.assertTrue(all(a.ok for a in clean.observations))
        self.tables[4][3][2] = "出租⻋"
        self.tables[5][2][3] = "654.32"
        outcome, rows = self.extract()
        self.assertEqual(outcome.status, "passed")
        self.assertEqual({a.name for a in outcome.observations if not a.ok},
                         {"raw_glyphs_match", "raw_masked_amount_blank"})
        self.assertEqual(rows[6][3], "出租车")
        self.assertEqual(rows[8][4], "")

    def test_missed_mask_fails_even_if_text_layer_is_empty(self):
        for raw_amount in ("", "654.32"):
            with self.subTest(raw_amount=raw_amount):
                self.tables[5][2][3] = raw_amount
                outcome, rows = self.extract(smudges=set())
                self.assertEqual(outcome.status, "failed")
                failed = {a.name for a in outcome.assertions if not a.ok}
                self.assertIn("smudge_detected", failed)
                self.assertIn("csv_matches_all_cells", failed)  # The required mask note is missing too.
                self.assertEqual(rows[8][4], raw_amount)

    def test_csv_header_and_all_six_cells_are_checked(self):
        tables = deepcopy(pdf.TRUTH)
        tables[4][2][1] = None
        tables[5][2][3] = "1,875.00"
        raw = [{"page": page, "table": table} for page, table in tables.items()]
        smudges = {(5, 2)}
        rows = [["来源页码", "日期", "类别", "项目", "金额(元)", "备注"], *pdf._postprocess(raw, smudges)]
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "expenses.csv"

        def mismatch(data):
            with path.open("w", encoding="utf-8", newline="") as fh:
                csv.writer(fh).writerows(data)
            return pdf._check_csv(path)[1]

        self.assertEqual(mismatch(rows), "")
        for index, wrong in [
            (0, ["错误列名"] * 6),
            (1, rows[1][:-1]),
            (2, [*rows[2], "多余列"]),
            (5, [*rows[5][:5], ""]),
            (8, [*rows[8][:5], "金额 1,875.00"]),
            (8, [*rows[8][:4], "1,875.00", rows[8][5]]),
        ]:
            with self.subTest(row=index, wrong=wrong):
                self.assertTrue(mismatch([*rows[:index], wrong, *rows[index + 1:]]))


class ReconciliationTest(unittest.TestCase):
    def exercise(self, rules=True):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        skill_md = self.work / "SKILL.md"
        text = "### GL to Subledger Reconciliation\n"
        if rules:
            text += "as of period end\nas of the same date\n"
            text += "| Individual item amount | > $10,000 | Supervisor review |\n"
            text += "| Unreconciled difference | Any amount | Cannot close |\n"
        skill_md.write_text(text, encoding="utf-8")
        return reconciliation.run(Mock(work=self.work, skill_md=skill_md))

    def report(self, case):
        return (self.work / case / "reconciliation_2026-11.md").read_text(encoding="utf-8")

    def test_opening_and_receipt_are_independent(self):
        self.assertEqual(self.exercise().status, "passed")
        for case in ("complete", "no_opening", "no_receipt", "both_missing"):
            with self.subTest(case=case):
                text = self.report(case)
                self.assertIn("本期交易净差额：29500.00", text)
                self.assertIn("不能结账", text)
                self.assertIn("AR-507 金额 15000.00；分类 待查", text)
                self.assertEqual("缺少凭据" in text, case in ("no_receipt", "both_missing"))
                if case in ("no_opening", "both_missing"):
                    self.assertIn("期末差额：未知", text)
                    self.assertNotIn("377500", text)
                else:
                    self.assertIn("期末差额：29500.00", text)

    def test_removing_receipt_changes_evidence_only(self):
        ar = deepcopy(reconciliation.AR_ROWS)
        next(r for r in ar if r[0] == "AR-507")[5] = ""
        with patch.object(reconciliation, "AR_ROWS", ar):
            self.assertEqual(self.exercise().status, "passed")
            line = next(s for s in self.report("complete").splitlines() if "AR-507" in s)
            self.assertIn("缺少凭据", line)
            self.assertIn("分类 待查", line)

    def test_wrong_report_fails_even_when_totals_match(self):
        render = reconciliation._render
        for original, wrong in [("期末差额：未知", "期末差额：29500.00"),
                                ("缺少凭据，标为待查", "凭据完整"),
                                ("分类 待查", "分类 时间性差异")]:
            with self.subTest(original=original), patch.object(
                reconciliation, "_render", lambda *args: render(*args).replace(original, wrong)
            ):
                self.assertEqual(self.exercise().status, "failed")

    def test_missing_rules_fail(self):
        self.assertEqual(self.exercise(rules=False).status, "failed")

    def test_different_cutoffs_in_same_month_fail(self):
        ar = deepcopy(reconciliation.AR_ROWS)
        next(r for r in ar if r[0] == "截止日")[1] = "2026-11-29"
        with patch.object(reconciliation, "AR_ROWS", ar):
            self.assertEqual(self.exercise().status, "failed")

    def test_close_depends_on_difference(self):
        self.assertIn("不能结账", reconciliation._conclusion(29500))
        self.assertIn("不能结账", reconciliation._conclusion(-0.01))
        self.assertNotIn("不能结账", reconciliation._conclusion(0))

    def test_report_must_have_unique_correct_conclusions_and_amounts(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        render = reconciliation._render
        for check, original, wrong in [
            ("supervisor_review", "需主管复核", "无需主管复核"),
            ("supervisor_review", "需主管复核。", "需主管复核。\n无需主管复核。"),
            ("cannot_close", "不能结账", "可以结账（此前不能结账）"),
            ("cannot_close", "不能结账。", "不能结账。\n可以结账。"),
            ("matched_6", "GL-1101 ↔ AR-501：50000.00", "GL-1101 ↔ AR-501：0.00"),
            ("matched_6", "## 已匹配", "## 已匹配\n- GL-1101 ↔ AR-501：50000.00"),
            ("closing_balances", "期末差额：29500.00", "期末差额：29500.0099"),
            ("closing_balances", "期末差额：未知", "期末差额：未知\n- 期末差额：29500.00"),
            ("movement_diff", "本期交易净差额：29500.00", "本期交易净差额：29500.001"),
        ]:
            with self.subTest(wrong=wrong), patch.object(
                reconciliation, "_render", lambda *args: render(*args).replace(original, wrong)
            ):
                checks, _ = reconciliation._exercise(work, "未知" in original, False)
                self.assertFalse(checks[check])

    def test_consistent_but_wrong_pairing_is_not_its_own_reference(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ar = deepcopy(reconciliation.AR_ROWS)
        ar[1][0], ar[2][0] = ar[2][0], ar[1][0]
        with patch.object(reconciliation, "AR_ROWS", ar):
            checks, _ = reconciliation._exercise(work, False, False)
        self.assertFalse(checks["matched_6"])
        self.assertTrue(checks["closing_balances"])
