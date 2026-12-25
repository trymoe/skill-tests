from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path

from skill_tests.context import Assertion, Context, Outcome

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="240" height="240" viewBox="0 0 240 240">
  <rect width="240" height="240" rx="32" fill="#c8642d"/>
  <circle cx="120" cy="120" r="64" fill="#f4efe6"/>
</svg>
"""

TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>社区咖啡角 · 季度回顾</title>
    __FONTS__
    <style>
        :root {
            --stage-bg: #14202b;
            --slide-bg: #f4efe6;
            --bg-secondary: #1d2b3a;
            --text-primary: #1d2b3a;
            --text-secondary: #5b6670;
            --accent: #c8642d;
            --font-display: 'Fraunces', 'Noto Serif CJK SC', serif;
            --font-body: 'DM Sans', 'Noto Sans CJK SC', sans-serif;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; }
__BASECSS__
        .slide { color: var(--text-primary); font-family: var(--font-body); padding: 96px 120px; }
        h1 { font-family: var(--font-display); font-weight: 900; font-size: 128px; line-height: 1.05; }
        h2 { font-family: var(--font-display); font-weight: 600; font-size: 84px; margin-bottom: 56px; }
        p, li { font-size: 40px; line-height: 1.5; }
        .kicker { font-size: 30px; letter-spacing: 8px; color: var(--accent); text-transform: uppercase; margin-bottom: 32px; }
        .dark { background: var(--bg-secondary); color: #f4efe6; }
        ul { list-style: none; }
        li { padding-left: 48px; position: relative; margin-bottom: 28px; }
        li::before { content: ""; position: absolute; left: 0; top: 24px; width: 22px; height: 22px; background: var(--accent); border-radius: 50%; }
        .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 48px; }
        .card { background: #fff; border-top: 10px solid var(--accent); padding: 48px; }
        .card .num { font-family: var(--font-display); font-size: 120px; font-weight: 900; color: var(--accent); }
        .logo { width: 240px; height: 240px; }
        .row { display: flex; align-items: center; gap: 80px; height: 100%; }
        .reveal { opacity: 0; transform: translateY(30px); transition: opacity 0.6s cubic-bezier(0.16, 1, 0.3, 1), transform 0.6s cubic-bezier(0.16, 1, 0.3, 1); }
        .slide.visible .reveal { opacity: 1; transform: translateY(0); }
        .deck-controls { color: #f4efe6; font: 24px var(--font-body); }
    </style>
</head>
<body>
    <div class="deck-viewport">
        <main class="deck-stage" id="deckStage">
            <section class="slide dark active visible">
                <div class="row">
                    <img class="logo reveal" src="assets/logo.svg" alt="社区咖啡角标志">
                    <div>
                        <p class="kicker reveal">2026 Q4</p>
                        <h1 class="reveal">社区咖啡角<br>季度回顾</h1>
                    </div>
                </div>
            </section>
            <section class="slide">
                <h2 class="reveal">本季度亮点</h2>
                <div class="grid">
                    <div class="card reveal"><div class="num">1,240</div><p>到店人次</p></div>
                    <div class="card reveal"><div class="num">36</div><p>社区活动场次</p></div>
                    <div class="card reveal"><div class="num">92%</div><p>回访问卷满意率</p></div>
                </div>
            </section>
            <section class="slide">
                <h2 class="reveal">做了哪些事</h2>
                <ul>
                    <li class="reveal">每周三晚的读书交换会</li>
                    <li class="reveal">与附近面包店合作的周末市集</li>
                    <li class="reveal">面向长者的手机使用小课堂</li>
                </ul>
            </section>
            <section class="slide">
                <h2 class="reveal">遇到的问题</h2>
                <ul>
                    <li class="reveal">周末高峰排队时间偏长</li>
                    <li class="reveal">志愿者排班不够稳定</li>
                </ul>
            </section>
            <section class="slide dark">
                <h2 class="reveal">下季度计划</h2>
                <ul>
                    <li class="reveal">增加一台咖啡机，缩短排队</li>
                    <li class="reveal">建立志愿者固定班表</li>
                    <li class="reveal">筹备一次社区摄影展</li>
                </ul>
            </section>
        </main>
    </div>
    <div class="deck-controls" id="counter">1 / 5</div>
    <script>
        class SlidePresentation {
            constructor() {
                this.slides = document.querySelectorAll('.slide');
                this.currentSlide = 0;
                this.stage = document.getElementById('deckStage');
                this.setupStageScale();
                this.setupKeyboardNav();
                this.showSlide(0);
            }
            setupStageScale() {
                const scale = () => {
                    const factor = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
                    const x = (window.innerWidth - 1920 * factor) / 2;
                    const y = (window.innerHeight - 1080 * factor) / 2;
                    this.stage.style.transform = 'translate(' + x + 'px, ' + y + 'px) scale(' + factor + ')';
                };
                scale();
                window.addEventListener('resize', scale);
            }
            setupKeyboardNav() {
                document.addEventListener('keydown', (e) => {
                    if (['ArrowRight', 'ArrowDown', ' ', 'PageDown'].includes(e.key)) { e.preventDefault(); this.showSlide(this.currentSlide + 1); }
                    else if (['ArrowLeft', 'ArrowUp', 'PageUp'].includes(e.key)) { e.preventDefault(); this.showSlide(this.currentSlide - 1); }
                });
            }
            showSlide(index) {
                this.currentSlide = Math.max(0, Math.min(index, this.slides.length - 1));
                this.slides.forEach((slide, i) => {
                    slide.classList.toggle('active', i === this.currentSlide);
                    slide.classList.toggle('visible', i === this.currentSlide);
                });
                document.getElementById('counter').textContent = (this.currentSlide + 1) + ' / ' + this.slides.length;
            }
        }
        new SlidePresentation();
    </script>
</body>
</html>
"""


def run(ctx: Context) -> Outcome:
    work = ctx.work
    skill = ctx.skill_checkout
    skill_text = (skill / "SKILL.md").read_text(encoding="utf-8")
    base_css = (skill / "viewport-base.css").read_text(encoding="utf-8")
    template_md = (skill / "html-template.md").read_text(encoding="utf-8")
    assets = work / "assets"
    assets.mkdir()
    (assets / "logo.svg").write_text(LOGO_SVG, encoding="utf-8")

    fonts_dir = ctx.root / "environments" / "browser" / "fonts"
    google = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@600;900&family=DM+Sans:wght@400;700&display=swap">'
    faces = []
    mapping = [
        ("DM Sans", 400, "DMSans-Regular.ttf"),
        ("DM Sans", 700, "DMSans-Bold.ttf"),
        ("Fraunces", 600, "Fraunces-SemiBold.ttf"),
        ("Fraunces", 900, "Fraunces-Black.ttf"),
    ]
    for family, weight, filename in mapping:
        blob = base64.b64encode((fonts_dir / filename).read_bytes()).decode()
        faces.append(
            f"@font-face {{ font-family: '{family}'; font-weight: {weight}; src: url(data:font/ttf;base64,{blob}) format('truetype'); }}"
        )
    embedded = "<style>\n" + "\n".join(faces) + "\n</style>"
    html = TEMPLATE.replace("__BASECSS__", base_css)
    deck_a = work / "deck-a-googlefonts.html"
    deck_b = work / "deck-b-embedded-fonts.html"
    deck_a.write_text(html.replace("__FONTS__", google), encoding="utf-8")
    deck_b.write_text(html.replace("__FONTS__", embedded), encoding="utf-8")

    fontconfig = work / "fonts.conf"
    fontconfig.write_text(_fontconfig(), encoding="utf-8")
    browser = _browse(ctx, deck_a, deck_b, fontconfig)

    try:
        extract_note = _extract_pptx(ctx, skill)
    except Exception as exc:
        # Building the optional sample also depends on python-pptx and writable storage.
        extract_note = f"extract-pptx.py 未完成，{type(exc).__name__} {str(exc)[-180:]}。"

    nav_ok = all(item["nav_ok"] for item in browser)
    img_ok = all(item["img_ok"] for item in browser)
    ratio_ok = all(abs(item["ratio"] - 1.778) < 0.02 for item in browser)
    b_offline = next(item for item in browser if item["deck"] == "B" and item["mode"] == "offline")
    b_font_ok = b_offline["dm_used"] and b_offline["fraunces_used"]

    assertions = [
        Assertion("skill_requires_local_stage", "viewport-base.css" in skill_text and "16:9" in skill_text),
        Assertion("template_mentions_web_fonts", "Google Fonts" in template_md or "Fontshare" in template_md),
        Assertion("keyboard_nav", nav_ok, json.dumps([
            {k: i[k] for k in ("deck", "mode", "counters", "visible_pages")} for i in browser
        ], ensure_ascii=False)),
        Assertion("local_image_offline", img_ok),
        Assertion("stage_ratio", ratio_ok),
        Assertion("embedded_fonts_offline", b_font_ok, json.dumps(b_offline, ensure_ascii=False)),
    ]
    # A is a compatibility probe. Only B is meant to preserve both fonts offline.
    observations = []
    font_notes = []
    for mode, label in (("offline", "断网"), ("online", "联网")):
        if mode == "online" and ctx.offline:
            font_notes.append("联网未测")
            continue
        sample = next(item for item in browser if item["deck"] == "A" and item["mode"] == mode)
        used = not sample["google_failed"] and sample["dm_used"] and sample["fraunces_used"]
        observations.append(Assertion(f"google_fonts_{mode}", used, json.dumps(sample, ensure_ascii=False)))
        font_notes.append(f"{label}时{'两款字体均生效' if used else '未同时使用两款指定字体'}，实际渲染{_font_names(sample)}")

    observed = (
        f"两版页码与可见正文{'一致' if nav_ok else '不一致'}，首页本地图片{'可见' if img_ok else '未正常显示'}，"
        f"舞台比例{'符合' if ratio_ok else '偏离'} 16:9。"
        f"交付版 B 离线{'使用了两款嵌入字体' if b_font_ok else '未通过嵌入字体检查'}，实际渲染{_font_names(b_offline)}。"
        f"外链对照版 A {'，'.join(font_notes)}。{extract_note}"
    )
    return Outcome(
        status="passed" if all(a.ok for a in assertions) else "failed",
        input="将“社区咖啡角 · 季度回顾”提纲和本地 SVG 做成 5 页 HTML 演示，支持方向键翻页。交付版嵌入字体，另做 Google Fonts 外链对照版。",
        method="按上游说明生成 HTML，内联 viewport-base.css。用 Playwright 在首页和每次翻页后核对页码与实际可见页，检查正文、首页图片和舞台比例。核对第 1 页英文和第 2 页数字实际渲染的 DM Sans 和 Fraunces。交付版 B 嵌入 OFL 字体子集，对照版 A 单独记录外链字体表现。",
        expected="两版均有 5 页，方向键可前后翻页，本地图片完整，舞台比例为 16:9。交付版断网后仍须使用两款指定字体。",
        observed=observed,
        coverage="5 页 HTML 演示的键盘导航、本地图片、舞台比例和离线嵌入字体渲染。",
        limit="上游模板使用外链字体时，断网后西文字体可能回退。外链字体表现与 extract-pptx.py 只作观察。未测触屏、完整 PPT 转网页、PDF 导出和部署。",
        assertions=assertions,
        observations=observations,
    )


def _font_names(sample: dict) -> str:
    return "、".join(font.split(" (")[0] for fonts in sample["platform_fonts"].values() for font in fonts)


def _fontconfig() -> str:
    return """<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>
  <selectfont>
    <rejectfont>
      <pattern><patelt name="family"><string>DM Sans</string></patelt></pattern>
      <pattern><patelt name="family"><string>Fraunces</string></patelt></pattern>
    </rejectfont>
  </selectfont>
</fontconfig>
"""


def _slide_state(page) -> dict:
    return page.evaluate("""() => {
        // Inspect the final frame of CSS transitions without a fixed delay.
        for (const a of document.getAnimations()) if (a instanceof CSSTransition) a.finish();
        const visible = el => {
            if (!el?.checkVisibility({opacityProperty: true, visibilityProperty: true})) return false;
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0 && r.left < innerWidth && r.right > 0 &&
                r.top < innerHeight && r.bottom > 0;
        };
        const slides = [...document.querySelectorAll('.slide')];
        const shown = slides.filter(visible);
        const current = shown[0];
        const readable = slides.length === 5 && shown.length === 1 && current.querySelector('h1,h2') &&
            [...current.querySelectorAll('h1,h2,p,li,.num')].every(el => visible(el) && el.textContent.trim());
        const img = slides[0]?.querySelector('img.logo');
        const counter = document.querySelector('#counter');
        return {
            slide: readable ? slides.indexOf(current) + 1 : null,
            counter: visible(counter) ? counter.innerText : '',
            img: visible(img) && img.complete && img.naturalWidth > 0 &&
                img.src === new URL('assets/logo.svg', document.baseURI).href
        };
    }""")


def _browse(ctx: Context, deck_a: Path, deck_b: Path, fontconfig: Path) -> list[dict]:
    from playwright.sync_api import sync_playwright

    results = []
    env_backup = os.environ.get("FONTCONFIG_FILE")
    os.environ["FONTCONFIG_FILE"] = str(fontconfig)
    try:
        with sync_playwright() as p:
            browser = ctx.launch_chromium(p)
            for label, deck in (("A", deck_a), ("B", deck_b)):
                for mode in ("offline",) if ctx.offline else ("online", "offline"):
                    context = browser.new_context(viewport={"width": 1440, "height": 900}, offline=(mode == "offline"))
                    page = context.new_page()
                    failed = []
                    page.on("requestfailed", lambda req: failed.append(req.url))
                    page.goto(deck.resolve().as_uri(), wait_until="load")
                    states = [_slide_state(page)]
                    dm_used, dm_fonts = _rendered_font(
                        page, ".slide.visible .kicker", "DMSans-Regular", external=label == "A"
                    ) if states[0]["slide"] == 1 else (False, [])
                    fraunces_used, fraunces_fonts = False, []
                    for step, key in enumerate(["ArrowRight"] * 5 + ["ArrowLeft"]):
                        page.keyboard.press(key)
                        states.append(_slide_state(page))
                        if step == 0 and states[-1]["slide"] == 2:
                            fraunces_used, fraunces_fonts = _rendered_font(
                                page, ".slide.visible .num", "Fraunces-Black", external=label == "A"
                            )
                    expected = [1, 2, 3, 4, 5, 5, 4]
                    counters = [s["counter"] for s in states]
                    visible_pages = [s["slide"] for s in states]
                    stage = page.evaluate(
                        """() => { const r = document.getElementById('deckStage').getBoundingClientRect(); return r.width / r.height; }"""
                    )
                    results.append(
                        {
                            "deck": label,
                            "mode": mode,
                            "counters": counters,
                            "visible_pages": visible_pages,
                            "nav_ok": visible_pages == expected and counters == [f"{n} / 5" for n in expected],
                            "img_ok": states[0]["img"],
                            "ratio": float(stage),
                            "dm_used": dm_used,
                            "fraunces_used": fraunces_used,
                            "platform_fonts": {"kicker": dm_fonts, "num": fraunces_fonts},
                            "google_failed": any("fonts.googleapis.com" in u for u in failed),
                        }
                    )
                    context.close()
            browser.close()
    finally:
        if env_backup is None:
            os.environ.pop("FONTCONFIG_FILE", None)
        else:
            os.environ["FONTCONFIG_FILE"] = env_backup
    (ctx.work / "browser.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def _uses_face(fonts: list[dict], expected_face: str, *, external: bool, weight_verified: bool = False) -> bool:
    # Google Fonts includes optical size in some PostScript names. The bundled files have fixed names.
    pattern = {
        "DMSans-Regular": r"DMSans(?:[1-9][0-9]*pt)?-Regular",
        "Fraunces-Black": r"Fraunces-(?:[1-9][0-9]*pt)?Black",
    }[expected_face] if external else re.escape(expected_face)
    for font in fonts:
        if not font["isCustomFont"]:
            return False
        name = font["postScriptName"]
        if re.fullmatch(pattern, name):
            continue
        # A variable web font may report just "Fraunces-" without a style suffix.
        if not (external and weight_verified and name == expected_face.split("-")[0] + "-"):
            return False
    return bool(fonts)


def _rendered_font(page, selector: str, expected_face: str, *, external: bool) -> tuple[bool, list[str]]:
    page.locator(selector).first.wait_for(state="visible", timeout=5000)
    page.evaluate("document.fonts.ready.then(() => true)")
    cdp = page.context.new_cdp_session(page)
    try:
        cdp.send("DOM.enable")
        cdp.send("CSS.enable")
        doc = cdp.send("DOM.getDocument")
        node = cdp.send("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": selector})
        info = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node["nodeId"]})
    finally:
        cdp.detach()
    fonts = [f for f in info["fonts"] if f["glyphCount"] > 0]
    if not fonts:
        raise RuntimeError(f"{selector} 未采集到渲染字形，无法验证 {expected_face}")
    verified = False
    if external and any(f["postScriptName"].endswith("-") for f in fonts):
        family, weight = {"DMSans-Regular": ("DM Sans", 400), "Fraunces-Black": ("Fraunces", 900)}[expected_face]
        verified = page.locator(selector).first.evaluate(
            """(el, [family, weight]) => Number(getComputedStyle(el).fontWeight) === weight &&
                [...document.fonts].some(face => {
                    const [min, max = min] = face.weight.split(' ').map(Number);
                    return face.family === family && face.status === 'loaded' && min <= weight && weight <= max;
                })""", [family, weight],
        )
    used = _uses_face(fonts, expected_face, external=external, weight_verified=verified)
    return used, [f"{f['postScriptName']} ({f['glyphCount']})" for f in fonts]


def _extract_pptx(ctx: Context, skill: Path) -> str:
    script = skill / "scripts" / "extract-pptx.py"
    if not script.exists():
        return "未找到 extract-pptx.py。"
    # Build a tiny pptx with python-pptx for the extra observation.
    from pptx import Presentation
    from pptx.util import Inches

    pptx_path = ctx.work / "sample.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(1))
    box.text_frame.text = "封面"
    slide.notes_slide.notes_text_frame.text = "备注"
    prs.save(str(pptx_path))
    out = ctx.work / "pptx_extract"
    proc = ctx.observe([ctx.python(), str(script), str(pptx_path), str(out)], cwd=skill, timeout=60)
    if proc.returncode == 124:
        return "extract-pptx.py 超时（退出码 124），仅记录观察。"
    detail = (proc.stderr or proc.stdout).strip()[-180:] if proc.returncode else ""
    return f"extract-pptx.py 退出码 {proc.returncode}。{detail}"
