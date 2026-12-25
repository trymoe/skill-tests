import tempfile
import unittest
import zipfile
from importlib import import_module
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import Mock, patch

from tests.docx import run as docx
from tests.pptx import run as pptx
from tests.xlsx import run as xlsx

creator = import_module("tests.skill-creator.run")


class OfficeTest(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ctx = Mock(work=self.work, skill_checkout=self.work)
        self.ctx.sha256.side_effect = Path.read_bytes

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
