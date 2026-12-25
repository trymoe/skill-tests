import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from subprocess import TimeoutExpired
from unittest.mock import patch

from skill_tests import context
from skill_tests.catalog import load_one
from skill_tests.paths import TESTS

slides = import_module("tests.frontend-slides.run")


class SlidesTest(unittest.TestCase):
    sample = dict(mode="offline", counters=[], visible_pages=[], nav_ok=True, img_ok=True, ratio=16 / 9,
                  google_failed=False, dm_used=True, fraunces_used=True, platform_fonts={})

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.object(context, "WORK", Path(tmp.name)), patch.object(context, "collect", return_value={}):
            self.ctx = context.Context(load_one(TESTS / "frontend-slides"), offline=True)
        self.ctx.skill_checkout = work = self.ctx.work
        (work / "SKILL.md").write_text("16:9 viewport-base.css", encoding="utf-8")
        (work / "html-template.md").write_text("Google Fonts", encoding="utf-8")
        (work / "viewport-base.css").write_text(
            ".deck-stage{width:1920px;height:1080px;transform-origin:0 0}"
            ".slide{position:absolute;inset:0;visibility:hidden}.slide.active{visibility:visible}"
            "#counter{position:fixed;bottom:0}",
            encoding="utf-8",
        )

    def test_embedded_faces_render_offline(self):
        result = slides.run(self.ctx)
        self.assertEqual(result.status, "passed")
        self.assertTrue(all(a.ok for a in result.assertions))
        self.assertEqual([(a.name, a.ok) for a in result.observations], [("google_fonts_offline", False)])
        self.assertIn("联网未测", result.observed)

    def test_counter_advances_while_page_stalls_at_two(self):
        stalled = slides.TEMPLATE.replace("i === this.currentSlide", "i === Math.min(1, this.currentSlide)")
        with patch.object(slides, "TEMPLATE", stalled):
            result = slides.run(self.ctx)
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["keyboard_nav"])

    def test_transparent_pages_fail_despite_visible_css_visibility(self):
        with patch.object(slides, "TEMPLATE", slides.TEMPLATE.replace("</style>", ".slide{opacity:0!important}</style>")):
            result = slides.run(self.ctx)
        self.assertIn("keyboard_nav", [a.name for a in result.assertions if not a.ok])

    def test_hidden_logo_fails_even_if_decoded(self):
        with patch.object(slides, "TEMPLATE", slides.TEMPLATE.replace("<img ", '<img style="display:none" ')):
            result = slides.run(self.ctx)
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["local_image_offline"])

    def test_optional_sample_creation_failure_is_reported_only(self):
        decks = [dict(self.sample, deck="A"), dict(self.sample, deck="B")]
        with patch.object(slides, "_browse", return_value=decks), patch.object(
            slides, "_extract_pptx", side_effect=OSError("sample creation failed")
        ):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "passed")
        self.assertIn("sample creation failed", result.observed)

    def test_optional_extraction_timeout_is_reported_only(self):
        decks = [dict(self.sample, deck="A"), dict(self.sample, deck="B")]
        script = self.ctx.skill_checkout / "scripts" / "extract-pptx.py"
        script.parent.mkdir()
        script.touch()
        with patch.object(slides, "_browse", return_value=decks), patch.object(
            self.ctx, "run", side_effect=TimeoutExpired([str(script)], 60)
        ):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "passed")
        self.assertIn("超时（退出码 124）", result.observed)

    def test_only_external_faces_may_have_optical_sizes(self):
        for face, sized, wrong in [
            ("DMSans-Regular", "DMSans9pt-Regular", "DMSans9pt-Bold"),
            ("Fraunces-Black", "Fraunces-9ptBlack", "Fraunces-9ptSemiBold"),
            ("Fraunces-Black", "Fraunces-144ptBlack", "Fraunces-144ptBlackItalic"),
        ]:
            with self.subTest(face=sized):
                font = {"postScriptName": sized, "isCustomFont": True}
                self.assertTrue(slides._uses_face([font], face, external=True))
                self.assertFalse(slides._uses_face([font], face, external=False))
                self.assertFalse(slides._uses_face([dict(font, isCustomFont=False)], face, external=True))
                for other in [wrong, "NotoSansCJKsc-Regular"]:
                    self.assertFalse(slides._uses_face([font, dict(font, postScriptName=other)], face, external=True))

    def test_incomplete_external_name_requires_verified_weight(self):
        font = {"postScriptName": "Fraunces-", "isCustomFont": True}
        self.assertFalse(slides._uses_face([font], "Fraunces-Black", external=True))
        self.assertTrue(slides._uses_face([font], "Fraunces-Black", external=True, weight_verified=True))
        self.assertFalse(slides._uses_face([font], "Fraunces-Black", external=False, weight_verified=True))
        self.assertFalse(slides._uses_face([font], "DMSans-Regular", external=True, weight_verified=True))

    def test_no_web_fonts_or_failed_requests(self):
        # No stylesheet request is made, so google_failed is false even when both fonts fall back.
        with patch.object(slides, "TEMPLATE", slides.TEMPLATE.replace("__FONTS__", "")):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "failed")
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["embedded_fonts_offline"])
        self.assertFalse(result.observations[0].ok)
        self.assertTrue(self.ctx.versions["chromium"])

    def test_external_font_modes_are_independent_observations(self):
        self.ctx.offline = False
        decks = [dict(self.sample, deck="A", mode="online"), dict(self.sample, deck="A", google_failed=True),
                 dict(self.sample, deck="B", mode="online"), dict(self.sample, deck="B")]
        with patch.object(slides, "_browse", return_value=decks):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "passed")
        self.assertEqual({a.name: a.ok for a in result.observations},
                         {"google_fonts_offline": False, "google_fonts_online": True})
        self.assertNotIn("联网未测", result.observed)

    def test_dm_sans_alone_cannot_pass_embedded_check(self):
        decks = [dict(self.sample, deck="A"), dict(self.sample, deck="B", fraunces_used=False)]
        with patch.object(slides, "_browse", return_value=decks):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "failed")
        self.assertEqual([a.name for a in result.assertions if not a.ok], ["embedded_fonts_offline"])

    def test_both_decks_still_need_working_slides(self):
        decks = [dict(self.sample, deck="A", img_ok=False), dict(self.sample, deck="B", nav_ok=False, ratio=1)]
        with patch.object(slides, "_browse", return_value=decks):
            result = slides.run(self.ctx)
        self.assertEqual(result.status, "failed")
        self.assertEqual({a.name for a in result.assertions if not a.ok},
                         {"keyboard_nav", "local_image_offline", "stage_ratio"})
