from __future__ import annotations

import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt

from skill_tests.context import Assertion, Context, Outcome
from skill_tests.office import repack as _repack


def run(ctx: Context) -> Outcome:
    work = ctx.work
    original = work / "original.pptx"
    _generate(original)
    before = ctx.sha256(original)

    copy = work / "copy.pptx"
    copy.write_bytes(original.read_bytes())
    unpacked = work / "unpacked"
    with zipfile.ZipFile(copy) as zf:
        zf.extractall(unpacked)
    slide_part = "ppt/slides/slide2.xml"
    slide2 = unpacked / slide_part
    xml = slide2.read_text(encoding="utf-8")
    if xml.count("季度业绩概览") != 1:
        raise RuntimeError("slide 2 title text not found exactly once")
    slide2.write_text(xml.replace("季度业绩概览", "本季度总结"), encoding="utf-8")
    edited = work / "edited.pptx"
    _repack(unpacked, edited)

    skill = ctx.skill_checkout
    text = ctx.run([ctx.python(), str(skill / "scripts" / "slide_text.py"), str(edited)], cwd=skill)
    validate = ctx.run(
        [ctx.python(), str(skill / "scripts" / "office" / "validate.py"), str(edited), "--original", str(original)],
        cwd=skill,
    )
    after = ctx.sha256(original)

    changed = _changed_parts(original, edited)
    masters_same = not any(
        name.startswith(("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/", "ppt/slides/_rels/"))
        for name in changed
    )
    notes_same = not any(name.startswith("ppt/notesSlides/") for name in changed)
    with zipfile.ZipFile(edited) as zf:
        actual = zf.read(slide_part).decode("utf-8")
    only_title = changed == {slide_part} and actual.replace("本季度总结", "季度业绩概览", 1) == xml

    reopened = Presentation(edited)
    notes_same = notes_same and all(s.has_notes_slide and s.notes_slide.notes_text_frame.text for s in reopened.slides)
    title = reopened.slides[1].shapes[0]
    title_ok = title.has_text_frame and title.text == "本季度总结"
    text_ok = text.returncode == 0 and "本季度总结" in text.stdout.splitlines()
    if title_ok:
        title.text_frame.paragraphs[0].runs[0].text = "本季度总结（再编辑）"
    reedit = work / "edited_reedit.pptx"
    reopened.save(reedit)
    saved = Presentation(reedit)
    saved_title = saved.slides[1].shapes[0]
    reedited = saved_title.has_text_frame and saved_title.text == "本季度总结（再编辑）"
    table_ok = _tables(Presentation(original)) == _tables(reopened) == _tables(saved)
    validate2 = ctx.run(
        [ctx.python(), str(skill / "scripts" / "office" / "validate.py"), str(reedit), "--original", str(original)],
        cwd=skill,
    )

    pdf_ok = False
    render_note = ""
    soffice = ctx.run(
        [ctx.python(), str(skill / "scripts" / "office" / "soffice.py"), "--headless", "--convert-to", "pdf", str(edited)],
        cwd=work,
        timeout=180,
    )
    pdf = work / "edited.pdf"
    if pdf.exists():
        ppm = ctx.run(["pdftoppm", "-jpeg", "-r", "80", str(pdf), str(work / "slide")])
        pdf_ok = ppm.returncode == 0 and any(work.glob("slide*.jpg"))
        render_note = "已转 PDF 并出图" if pdf_ok else f"出图失败: {ppm.stderr[-200:]}"
    else:
        render_note = f"转 PDF 失败: {(soffice.stdout + soffice.stderr)[-300:]}"

    thumbs = ctx.observe(
        [ctx.python(), str(skill / "scripts" / "thumbnail.py"), str(edited), "edited-thumbs"],
        cwd=work,
        timeout=180,
    )

    assertions = [
        Assertion("original_unchanged", before == after, before[:12]),
        Assertion("slide_text_new_title", title_ok and text_ok, f"exit={text.returncode} {text.stdout[:200]}"),
        Assertion("validate_passed", validate.returncode == 0 and "PASSED" in (validate.stdout + validate.stderr), (validate.stdout + validate.stderr)[-200:]),
        Assertion("masters_same", masters_same),
        Assertion("notes_same", notes_same),
        Assertion("only_slide2_changed", only_title, str(sorted(changed))),
        Assertion("table_kept", table_ok),
        Assertion("reedit_validate", validate2.returncode == 0 and "PASSED" in (validate2.stdout + validate2.stderr)),
        Assertion("title_editable", title_ok and reedited),
        Assertion("rendered", pdf_ok, render_note),
    ]
    status = "passed" if all(a.ok for a in assertions) else "failed"
    observed = (
        f"slide_text 退出码 {text.returncode}，新标题一致={title_ok and text_ok}；validate 退出码 {validate.returncode}；"
        f"原稿 sha256 前后{'相同' if before == after else '不同'}；母版/版式/主题{'一致' if masters_same else '有差异'}；"
        f"三页备注{'保留' if notes_same else '有变化'}；仅第 2 页标题变化={only_title}，表格不变={table_ok}；"
        f"再编辑标题回读一致={reedited}，校验退出码 {validate2.returncode}；{render_note}；thumbnail 退出码 {thumbs.returncode}。"
    )
    return Outcome(
        status=status,
        coverage="单页标题编辑，保留母版、表格和备注，校验再编辑与渲染",
        observations=[Assertion("thumbnail", thumbs.returncode == 0, (thumbs.stdout + thumbs.stderr)[-200:])],
        input="脚本生成 3 页演示稿：第 2 页标题“季度业绩概览”和 4×3 表格，三页均有讲者备注。任务：在副本中把第 2 页标题改为“本季度总结”，保留母版和讲者备注。",
        method="按上游 SKILL.md 复制、解包，替换第 2 页标题后重新打包。运行 slide_text.py、validate.py --original、soffice、pdftoppm，核对原稿哈希及包内 XML。用 python-pptx 再改标题并另存，重新打开核对标题和表格。thumbnail.py 只作观察。",
        expected="原稿不变；副本第 2 页标题变为“本季度总结”且可再编辑；表格和三页备注仍在；母版不变；校验通过。",
        observed=observed,
        limit="只测改标题；未测复制页、删页、套模板、图表和动画。标题是文本框而非占位符。未在 Microsoft PowerPoint 中打开。渲染图只用于确认能出图，不作为像素级验收。",
        assertions=assertions,
    )


def _generate(path: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    s1 = prs.slides.add_slide(blank)
    _box(s1, "季度经营回顾", 0.6, 0.5, 12, 1, 36)
    _box(s1, "汇报人：测试角色\n日期：2026-12-25", 0.6, 2.0, 10, 2, 20)
    s1.notes_slide.notes_text_frame.text = "封面备注：开场介绍议程。"

    s2 = prs.slides.add_slide(blank)
    _box(s2, "季度业绩概览", 0.6, 0.4, 12, 0.9, 32)
    table = s2.shapes.add_table(4, 3, Inches(0.6), Inches(1.6), Inches(8), Inches(2.4)).table
    data = [["月份", "收入(万元)", "订单数"], ["10月", "120", "340"], ["11月", "135", "365"], ["12月", "150", "402"]]
    for r, row in enumerate(data):
        for c, val in enumerate(row):
            table.cell(r, c).text = val
    s2.notes_slide.notes_text_frame.text = "第2页备注：说明收入逐月增长，12月含促销。"

    s3 = prs.slides.add_slide(blank)
    _box(s3, "下一步计划", 0.6, 0.4, 12, 0.9, 32)
    _box(s3, "扩展华东渠道\n优化售后响应", 0.6, 1.8, 10, 2, 20)
    s3.notes_slide.notes_text_frame.text = "结尾备注：确认负责人和时间点。"
    prs.save(str(path))


def _box(slide, text, x, y, w, h, size) -> None:
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.text = text
    for p in tf.paragraphs:
        for run in p.runs:
            run.font.size = Pt(size)
            run.font.bold = True


def _tables(deck) -> list:
    return [[[cell.text for cell in row.cells] for row in shape.table.rows]
            for shape in deck.slides[1].shapes if shape.has_table]


def _changed_parts(original: Path, edited: Path) -> set[str]:
    with zipfile.ZipFile(original) as a, zipfile.ZipFile(edited) as b:
        before, after = set(a.namelist()), set(b.namelist())
        return (before ^ after) | {name for name in before & after if a.read(name) != b.read(name)}
