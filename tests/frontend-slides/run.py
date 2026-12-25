from __future__ import annotations

import base64
import json
import os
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

    extract_note = _extract_pptx(ctx, skill)

    nav_ok = all(item["nav_ok"] for item in browser)
    img_ok = all(item["img_ok"] for item in browser)
    ratio_ok = all(abs(item["ratio"] - 1.778) < 0.02 for item in browser)
    a_offline = next(item for item in browser if item["deck"] == "A" and item["mode"] == "offline")
    b_offline = next(item for item in browser if item["deck"] == "B" and item["mode"] == "offline")
    a_font_fallback = a_offline["google_failed"] or (not a_used_dm)
    b_font_ok = _uses_family(b_offline, "DM Sans") or (b_offline["dm_loaded"] and b_offline["fraunces_loaded"])
    a_used_dm = _uses_family(a_offline, "DM Sans")

    assertions = [
        Assertion("skill_requires_local_stage", "viewport-base.css" in skill_text and "16:9" in skill_text),
        Assertion("template_mentions_web_fonts", "Google Fonts" in template_md or "Fontshare" in template_md),
        Assertion("keyboard_nav", nav_ok, json.dumps([{k: i[k] for k in ('deck', 'mode', 'counters')} for i in browser], ensure_ascii=False)),
        Assertion("local_image_offline", img_ok),
        Assertion("stage_ratio", ratio_ok),
        Assertion("embedded_fonts_offline", b_font_ok, json.dumps(b_offline, ensure_ascii=False)[:400]),
        Assertion("google_fonts_offline_fallback", a_font_fallback, json.dumps(a_offline, ensure_ascii=False)[:400]),
    ]
    required = [a for a in assertions if a.name != "google_fonts_offline_fallback"]
    if not all(a.ok for a in required):
        status = "failed"
    elif a_font_fallback:
        status = "partial"
    else:
        status = "passed"

    observed = (
        f"方向键翻页全部成功={nav_ok}；离线本地图片完整={img_ok}；舞台比例接近 16:9={ratio_ok}；"
        f"版本 A 离线 Google Fonts 失败或未实际用上 DM Sans={a_font_fallback}，"
        f"A 实际字体 {a_offline.get('platform_fonts')}；"
        f"版本 B 离线仍加载嵌入字体={b_font_ok}，B 实际字体 {b_offline.get('platform_fonts')}。{extract_note}"
    )
    return Outcome(
        status=status,
        input="自拟 5 页提纲“社区咖啡角 · 季度回顾”，配本地 SVG。任务：做成 5 页 HTML 演示，使用本地素材，支持方向键翻页。另做嵌入字体对照版。",
        method="按上游 SKILL.md 与 html-template.md 生成单文件 HTML，完整内联运行时拉取的 viewport-base.css。用 Playwright 打开 file 页面，在离线上下文按方向键；用 fontconfig 屏蔽本地同名字体后检查实际字体。版本 A 使用模板默认的 Google Fonts 链接，版本 B 把 OFL 字体子集嵌入文件。",
        expected="共 5 页；方向键可前后翻页；离线时图片和字体完整。",
        observed=observed[:2000],
        limit="按模板默认写法使用在线字体时，断网后西文字体可能回退，因此即使翻页和本地图片通过也记为 partial。未测触屏、完整 PPT 转网页、PDF 导出和部署。extract-pptx.py 仅作附加观察。",
        assertions=assertions,
        environment_extra=["playwright", "chrome"],
    )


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


def _browse(ctx: Context, deck_a: Path, deck_b: Path, fontconfig: Path) -> list[dict]:
    from playwright.sync_api import sync_playwright

    results = []
    env_backup = os.environ.get("FONTCONFIG_FILE")
    os.environ["FONTCONFIG_FILE"] = str(fontconfig)
    try:
        with sync_playwright() as p:
            launch_kwargs = {"headless": True}
            chrome = Path("/usr/bin/google-chrome")
            if chrome.exists():
                launch_kwargs["executable_path"] = str(chrome)
            browser = p.chromium.launch(**launch_kwargs)
            for label, deck in (("A", deck_a), ("B", deck_b)):
                for mode in ("offline",) if ctx.offline else ("online", "offline"):
                    context = browser.new_context(viewport={"width": 1440, "height": 900}, offline=(mode == "offline"))
                    page = context.new_page()
                    failed = []
                    page.on("requestfailed", lambda req: failed.append(req.url))
                    page.goto(deck.resolve().as_uri(), wait_until="domcontentloaded")
                    page.wait_for_timeout(1200)
                    counters = [page.locator("#counter").inner_text()]
                    visible_ok = True
                    for key in ["ArrowRight", "ArrowRight", "ArrowRight", "ArrowRight", "ArrowRight", "ArrowLeft"]:
                        page.keyboard.press(key)
                        page.wait_for_timeout(250)
                        counters.append(page.locator("#counter").inner_text())
                        vis = page.evaluate(
                            """() => [...document.querySelectorAll('.slide')].filter(s => getComputedStyle(s).visibility === 'visible').length"""
                        )
                        visible_ok = visible_ok and vis == 1
                    expected = ["1 / 5", "2 / 5", "3 / 5", "4 / 5", "5 / 5", "5 / 5", "4 / 5"]
                    fonts = page.evaluate(
                        """() => ({
                          dm: document.fonts.check('400 40px "DM Sans"'),
                          fraunces: document.fonts.check('900 100px Fraunces')
                        })"""
                    )
                    platform_fonts = _platform_fonts(page, ".kicker")
                    img = page.evaluate(
                        """() => { const i = document.querySelector('img'); return {complete: i.complete, w: i.naturalWidth}; }"""
                    )
                    stage = page.evaluate(
                        """() => { const r = document.getElementById('deckStage').getBoundingClientRect(); return r.width / r.height; }"""
                    )
                    results.append(
                        {
                            "deck": label,
                            "mode": mode,
                            "counters": counters,
                            "nav_ok": counters == expected and visible_ok,
                            "img_ok": bool(img["complete"] and img["w"] > 0),
                            "ratio": float(stage),
                            "dm_loaded": bool(fonts["dm"]),
                            "fraunces_loaded": bool(fonts["fraunces"]),
                            "platform_fonts": platform_fonts,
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


def _platform_fonts(page, selector: str) -> list[str]:
    try:
        cdp = page.context.new_cdp_session(page)
        cdp.send("DOM.enable")
        cdp.send("CSS.enable")
        doc = cdp.send("DOM.getDocument")
        node = cdp.send("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": selector})
        info = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node["nodeId"]})
        return [f"{item.get('familyName')} ({item.get('glyphCount')})" for item in info.get("fonts", [])]
    except Exception as exc:  # noqa: BLE001
        return [f"cdp-unavailable: {exc}"]


def _uses_family(item: dict, family: str) -> bool:
    blob = " ".join(item.get("platform_fonts") or []).lower()
    return family.lower() in blob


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
    proc = ctx.run([ctx.python(), str(script), str(pptx_path), str(out)], cwd=skill, timeout=60)
    return f" extract-pptx.py 退出码 {proc.returncode}。"
