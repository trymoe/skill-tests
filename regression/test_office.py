import tempfile
import unittest
import zipfile
from importlib import import_module
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import Mock, patch

from docx.document import Document
from pptx.presentation import Presentation

from tests.docx import run as docx
from tests.pptx import run as pptx
from tests.xlsx import run as xlsx

creator = import_module("tests.skill-creator.run")


class OfficeTest(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ctx = Mock(work=self.work, skill_checkout=self.work)
        self.ctx.sha256.side_effect = Path.read_bytes
        self.ctx.run.return_value = CompletedProcess([], 0, "本季度总结\nPASSED\n", "")
        self.ctx.observe.return_value = CompletedProcess([], 1, "", "thumbnail unavailable")

    def test_optional_docx_previews_do_not_gate_page_count(self):
        (self.work / "edited.pdf").touch()
        self.ctx.run.return_value = CompletedProcess([], 0, "Pages: 2", "")
        result = docx.run(self.ctx)
        self.assertTrue(next(a.ok for a in result.assertions if a.name == "rendered_two_pages"))
        self.assertEqual([(a.name, a.ok) for a in result.observations], [("page_images", False)])

    def workbook(self):
        for name, rows in xlsx.SOURCES.items():
            xlsx._write_source(self.work / name, rows)
        path = self.work / "merged.xlsx"
        xlsx._merge(self.work, path)
        return xlsx.load_workbook(path)

    def test_same_row_counts_do_not_hide_bad_orders(self):
        wb = self.workbook()
        self.assertEqual(xlsx._orders_match(wb), (True, True))
        wb["合并去重"]["A3"] = "A003"
        self.assertEqual(xlsx._orders_match(wb), (False, True))
        wb["重复订单"]["A2"] = "不存在"
        self.assertEqual(xlsx._orders_match(wb), (False, False))

    def test_duplicate_month_or_total_is_not_overwritten(self):
        for label in ("2026-11", "合计"):
            with self.subTest(label=label):
                wb = xlsx.Workbook()
                wb.active.title = "按月汇总"
                wb.active.append(["月份", "订单数", "实收金额合计"])
                wb.active.append([label, 999, 99999])
                wb.active.append([label, 3, 3370])
                with self.assertRaisesRegex(ValueError, "重复"):
                    xlsx._read_summary(wb, "test.xlsx")

    def test_every_month_and_total_must_have_formula_references(self):
        wb = self.workbook()
        self.assertTrue(xlsx._has_formulas(wb))
        for address, constant in (("B2", "=4"), ("C3", "=3370"), ("C4", "=4735"), ("C5", 11545.5)):
            with self.subTest(address=address):
                cell = wb["按月汇总"][address]
                original = cell.value
                cell.value = constant
                self.assertFalse(xlsx._has_formulas(wb))
                cell.value = original

    def test_recalculation_changes_one_amount_per_month(self):
        with patch.object(xlsx, "_recalculate", return_value={"total_formulas": 8}), \
                patch.object(xlsx, "_read_summary", return_value={}):
            xlsx.run(self.ctx)
        original = xlsx.load_workbook(self.work / "merged.xlsx")["合并去重"]
        modified = xlsx.load_workbook(self.work / "merged_modified.xlsx")["合并去重"]
        edits = [(a[4], b[3] - a[3]) for a, b in zip(original.values, modified.values) if b[3] != a[3]]
        self.assertCountEqual(edits, [("2026-10", 100), ("2026-11", 200), ("2026-12", 300)])

    def run_slides(self):
        (self.work / "edited.pdf").touch()
        (self.work / "slide-1.jpg").touch()
        outcome = pptx.run(self.ctx)
        return {a.name for a in outcome.assertions if not a.ok}

    def test_wrong_title_and_changed_table_fail_despite_new_title_in_output(self):
        repack = pptx._repack

        def corrupt(directory, target):
            part = directory / "ppt/slides/slide2.xml"
            xml = part.read_text().replace("本季度总结", "季度业绩概览（本季度总结）")
            part.write_text(xml.replace(">120<", ">99999<"))
            repack(directory, target)

        with patch.object(pptx, "_repack", corrupt):
            self.assertEqual(self.run_slides(), {"slide_text_new_title", "table_kept", "only_slide2_changed", "title_editable"})

    def test_reedit_must_persist_to_disk(self):
        save = Presentation.save

        def no_edit(deck, path):
            if Path(path).name == "edited_reedit.pptx":
                return Path(path).write_bytes((self.work / "edited.pptx").read_bytes())
            return save(deck, path)

        with patch.object(Presentation, "save", no_edit):
            self.assertEqual(self.run_slides(), {"title_editable"})

    def test_slide_text_error_fails_even_with_title_in_output(self):
        self.ctx.run.side_effect = lambda cmd, **kw: (
            CompletedProcess(cmd, 1, "本季度总结\n", "failed")
            if str(cmd[1]).endswith("slide_text.py") else self.ctx.run.return_value
        )
        self.assertEqual(self.run_slides(), {"slide_text_new_title"})

    def test_docx_extra_replacement_cannot_cover_up_a_missed_paragraph(self):
        repack = docx._repack

        def corrupt(directory, target):
            repack(directory, target)
            doc = docx.Document(target)
            doc.paragraphs[1].text = "本计划书适用于远山项目的实施阶段。"
            doc.paragraphs[0].text = "远山项目远山项目计划书"
            doc.paragraphs[-1].text = "错误项目的主要风险是第三方接口延期。"
            doc.save(target)

        with patch.object(docx, "_repack", corrupt):
            checks = {a.name: a.ok for a in docx.run(self.ctx).assertions}
        self.assertFalse(checks["body_replaced"])
        self.assertFalse(checks["editable"])

    def test_docx_resave_is_checked_independently(self):
        save = Document.save

        def alter(doc, path):
            if Path(path).name == "original.docx":
                # Simulate merge_runs.py for this test of the saved document.
                doc.paragraphs[1].text = doc.paragraphs[1].text
            if Path(path).name == "edited_resaved.docx":
                doc.paragraphs[-1].text = "内容丢失"
            save(doc, path)

        with patch.object(Document, "save", alter):
            checks = {a.name: a.ok for a in docx.run(self.ctx).assertions}
        self.assertTrue(checks["body_replaced"])
        self.assertFalse(checks["editable"])

    def test_docx_cell_width(self):
        original, edited = self.work / "a.docx", self.work / "b.docx"
        docx._generate(original)
        doc = docx.Document(original)
        doc.tables[0].cell(0, 0).width = docx.Twips(300)
        doc.save(edited)
        self.assertNotEqual(docx._table_sig(original), docx._table_sig(edited))

    def test_pptx_referenced_layout_change(self):
        repack = pptx._repack

        def alter_layout(unpacked, dest):
            layout = unpacked / "ppt/slideLayouts/slideLayout7.xml"
            layout.write_bytes(layout.read_bytes().replace(b'name="Blank"', b'name="Modified"'))
            repack(unpacked, dest)

        self.ctx.run.return_value = CompletedProcess([], 0, "", "")
        with patch.object(pptx, "_repack", alter_layout):
            assertions = {a.name: a.ok for a in pptx.run(self.ctx).assertions}
        self.assertFalse(assertions["masters_same"])
        self.assertFalse(assertions["only_slide2_changed"])

    def test_recalc_error_precedes_cache_read(self):
        success = CompletedProcess([], 0, '{"status":"success","total_errors":0,"total_formulas":8}', "")
        for failure, reason in [
            (CompletedProcess([], 1, success.stdout, "LibreOffice timeout"), "LibreOffice timeout"),
            (CompletedProcess([], 0, '{"error":"soffice missing"}', ""), "soffice missing"),
            (CompletedProcess([], 0, '{"status":"errors_found"}', ""), "errors_found"),
        ]:
            for first in (True, False):
                with self.subTest(reason=reason, first=first), patch.object(xlsx, "_read_summary") as read:
                    self.ctx.run.side_effect = [failure] if first else [success, failure]
                    with self.assertRaisesRegex(RuntimeError, reason):
                        xlsx.run(self.ctx)
                    self.assertEqual(read.call_count, 0 if first else 1)

    def test_missing_formula_value_names_cell(self):
        self.ctx.run.return_value = CompletedProcess([], 0, '{"status":"success","total_errors":0}', "")
        with self.assertRaisesRegex(ValueError, "merged.xlsx 按月汇总!B2"):
            xlsx.run(self.ctx)

    def _run_creator(self, *, corrupt=False):
        def simulate(cmd, **kwargs):
            if "-m" in cmd:
                package = Path(cmd[-1]) / "weekly-feedback-digest.skill"
                with zipfile.ZipFile(package, "w") as zf:
                    for file in Path(cmd[-2]).rglob("*.md"):
                        zf.writestr(file.relative_to(self.work).as_posix(), b"" if corrupt else file.read_bytes())
                return CompletedProcess(cmd, 0, "", "")
            if cmd[-1].endswith("bad-skill"):
                if corrupt:
                    return CompletedProcess(cmd, 1, "", "FileNotFoundError")
                return CompletedProcess(cmd, 1, "No YAML frontmatter found", "")
            return CompletedProcess(cmd, 0, "Skill is valid!", "")

        self.ctx.run.side_effect = simulate
        return creator.run(self.ctx)

    def test_creator_verified_package_passes(self):
        self.assertEqual(self._run_creator().status, "passed")

    def test_creator_empty_template_fails_even_when_archived_exactly(self):
        with patch.object(creator, "TEMPLATE", ""):
            result = self._run_creator()
        self.assertEqual(result.status, "failed")
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["template_fields"])

    def test_creator_broken_template_target_fails_even_with_correct_label(self):
        broken = creator.SKILL_MD.replace("](references/", "](missing/")
        with patch.object(creator, "SKILL_MD", broken):
            result = self._run_creator()
        self.assertEqual(result.status, "failed")
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["template_link"])

    def test_empty_archive_members_and_validator_crash_fail(self):
        result = self._run_creator(corrupt=True)
        self.assertEqual(result.status, "failed")
        self.assertEqual({a.name for a in result.assertions if not a.ok}, {"validate_bad", "package_contents"})

    def test_creator_empty_sections_and_commented_fields_fail(self):
        empty = creator.SKILL_MD.split("## 何时触发")[0] + (
            "## 何时触发\n## 输入\n## 步骤\n<!-- 合并重复反馈\n"
            "[模板](references/weekly-report-template.md) -->\n## 完成标准\n"
        )
        with patch.object(creator, "SKILL_MD", empty), patch.object(creator, "TEMPLATE", f"<!--\n{creator.TEMPLATE}\n-->"):
            result = self._run_creator()
        self.assertEqual({a.name for a in result.assertions if not a.ok},
                         {"trigger_and_steps", "template_link", "template_fields"})

    def test_creator_partial_link_fails(self):
        broken = creator.SKILL_MD.replace("[references/weekly-report-template.md]", "]")
        with patch.object(creator, "SKILL_MD", broken):
            result = self._run_creator()
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["template_link"])

    def test_creator_relative_link_with_dot_prefix_passes(self):
        with patch.object(creator, "SKILL_MD", creator.SKILL_MD.replace("](references/", "](./references/")):
            self.assertEqual(self._run_creator().status, "passed")
