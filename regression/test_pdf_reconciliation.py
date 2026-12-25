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

    def extract(self):
        raw = [{"page": page, "table": data} for page, data in self.tables.items()]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            ctx = Mock(work=work, skill_checkout=work)
            ctx.run.return_value = Mock(returncode=0, stdout="", stderr="")
            with (
                patch.object(pdf, "_generate"),
                patch.object(pdf, "_extract", return_value=raw),
                patch.object(pdf, "_smudged_cells", return_value={(5, 2)}),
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

    def test_clean_vs_corrected_output(self):
        self.assertEqual(self.extract()[0].status, "passed")
        self.tables[4][3][2] = "出租⻋"
        outcome, rows = self.extract()
        self.assertEqual(outcome.status, "partial")
        self.assertEqual(rows[6][3], "出租车")
        self.tables[4][3][2] = "出租车"
        self.tables[5][2][3] = "654.32"
        outcome, rows = self.extract()
        self.assertEqual(outcome.status, "partial")
        self.assertEqual(rows[8][4], "")


class ReconciliationTest(unittest.TestCase):
    def exercise(self, rules=True):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            skill_md = work / "SKILL.md"
            text = "### GL to Subledger Reconciliation\n"
            if rules:
                text += "as of period end\nas of the same date\n"
                text += "| Individual item amount | > $10,000 | Supervisor review |\n"
                text += "| Unreconciled difference | Any amount | Cannot close |\n"
            skill_md.write_text(text, encoding="utf-8")
            return reconciliation.run(Mock(work=work, skill_md=skill_md))

    def test_missing_starting_balance_limits_status(self):
        self.assertEqual(self.exercise().status, "partial")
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
