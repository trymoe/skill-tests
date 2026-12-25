import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from skill_tests import context
from skill_tests.catalog import load_one
from skill_tests.paths import TESTS

slides = import_module("tests.frontend-slides.run")


class SlidesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.object(context, "WORK", Path(tmp.name)), patch.object(context, "collect", return_value={}):
            self.ctx = context.Context(load_one(TESTS / "frontend-slides"), offline=True)
        self.ctx.skill_checkout = work = self.ctx.work
        (work / "SKILL.md").write_text("16:9 viewport-base.css", encoding="utf-8")
        (work / "html-template.md").write_text("Google Fonts", encoding="utf-8")
        (work / "viewport-base.css").write_text(
            ".deck-stage{width:1920px;height:1080px}.slide{visibility:hidden}.slide.active{visibility:visible}",
            encoding="utf-8",
        )

    def test_embedded_faces_render_offline(self):
        result = slides.run(self.ctx)
        self.assertEqual(result.status, "partial")
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["google_fonts_offline"])

    def test_no_web_fonts_or_failed_requests(self):
        # No stylesheet request is made, so google_failed is false even when both fonts fall back.
        with patch.object(slides, "TEMPLATE", slides.TEMPLATE.replace("__FONTS__", "")):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "failed")
        self.assertEqual({a.name for a in result.assertions if not a.ok}, {"embedded_fonts_offline", "google_fonts_offline"})
        self.assertTrue(self.ctx.versions["chromium"])

    def test_dm_sans_alone_cannot_pass_embedded_check(self):
        sample = dict(mode="offline", counters=[], nav_ok=True, img_ok=True, ratio=16 / 9,
                      google_failed=False, dm_used=True, fraunces_used=True, platform_fonts={})
        decks = [dict(sample, deck="A"), dict(sample, deck="B", fraunces_used=False)]
        with patch.object(slides, "_browse", return_value=decks):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "failed")
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["embedded_fonts_offline"])
