from __future__ import annotations

import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu, Inches, Pt

from skill_tests.context import Assertion, Context, Outcome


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
    slide2 = unpacked / "ppt" / "slides" / "slide2.xml"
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

    masters_same = _xml_same(original, edited, ["ppt/slideMasters/slideMaster1.xml", "ppt/slideLayouts/slideLayout1.xml", "ppt/theme/theme1.xml"])
    notes_same = _xml_same(
        original,
        edited,
        ["ppt/notesSlides/notesSlide1.xml", "ppt/notesSlides/notesSlide2.xml", "ppt/notesSlides/notesSlide3.xml"],
    )
    slides = {
        name: _member_hash(original, name) == _member_hash(edited, name)
        for name in ["ppt/slides/slide1.xml", "ppt/slides/slide2.xml", "ppt/slides/slide3.xml"]
    }

    reopened = Presentation(str(edited))
    notes = []
    table_ok = False
    title_found = False
    for i, slide in enumerate(reopened.slides, 1):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
            if shape.has_table:
                table_ok = True
        joined = "\n".join(texts)
        if i == 2 and "本季度总结" in joined:
            title_found = True
        note = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
        notes.append(note)
        if i == 2:
            for shape in slide.shapes:
                if shape.has_text_frame and "本季度总结" in shape.text_frame.text:
                    shape.text_frame.paragraphs[0].runs[0].text = "本季度总结（再编辑）"
    reedit = work / "edited_reedit.pptx"
    reopened.save(str(reedit))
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

    thumbs = ctx.run(
        [ctx.python(), str(skill / "scripts" / "thumbnail.py"), str(edited), "edited-thumbs"],
        cwd=work,
        timeout=180,
    )

    assertions = [
        Assertion("original_unchanged", before == after, before[:12]),
        Assertion("slide_text_new_title", "本季度总结" in text.stdout, text.stdout[:200]),
        Assertion("validate_passed", validate.returncode == 0 and "PASSED" in (validate.stdout + validate.stderr), (validate.stdout + validate.stderr)[-200:]),
        Assertion("masters_same", masters_same),
        Assertion("notes_same", notes_same and all(notes)),
        Assertion("only_slide2_changed", slides["ppt/slides/slide1.xml"] and (not slides["ppt/slides/slide2.xml"]) and slides["ppt/slides/slide3.xml"]),
        Assertion("table_kept", table_ok),
        Assertion("reedit_validate", validate2.returncode == 0),
        Assertion("title_editable", title_found),
        Assertion("rendered", pdf_ok, render_note),
        Assertion("thumbnail", thumbs.returncode == 0, (thumbs.stdout + thumbs.stderr)[-200:]),
    ]
    hard = [a for a in assertions if a.name != "thumbnail"]
    status = "passed" if all(a.ok for a in hard) else "failed"
    observed = (
        f"slide_text 含新标题={('本季度总结' in text.stdout)}；validate 退出码 {validate.returncode}；"
        f"原稿 sha256 前后{'相同' if before == after else '不同'}；母版/版式/主题{'一致' if masters_same else '有差异'}；"
        f"三页备注{'保留' if notes_same else '有变化'}；仅 slide2 变化={assertions[5].ok}；"
        f"再编辑校验退出码 {validate2.returncode}；{render_note}；thumbnail 退出码 {thumbs.returncode}。"
    )
    return Outcome(
        status=status,
        input="脚本生成 3 页演示稿：第 2 页标题“季度业绩概览”和 4×3 表格，三页均有讲者备注。任务：在副本中把第 2 页标题改为“本季度总结”，保留母版和讲者备注。",
        method="按上游 SKILL.md 编辑流程：复制、解包、只改 slide2 标题文字、在解包目录内重新打包；运行 slide_text.py、validate.py --original、soffice 转 PDF、pdftoppm、thumbnail.py；比对原稿哈希与母版/备注 XML；再用 python-pptx 打开并改标题另存。",
        expected="原稿不变；副本第 2 页标题变为“本季度总结”且可再编辑；表格和三页备注仍在；母版不变；校验通过。",
        observed=observed,
        limit="只测改标题；未测复制页、删页、套模板、图表和动画。标题是文本框而非占位符。未在 Microsoft PowerPoint 中打开。渲染图只用于确认能出图，不作为像素级验收。",
        assertions=assertions,
        environment_extra=["python-pptx", "Pillow", "lxml", "defusedxml"],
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


def _repack(unpacked: Path, dest: Path) -> None:
    if dest.exists():
        dest.unlink()
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(unpacked.rglob("*")):
            if file.is_file():
                zf.write(file, file.relative_to(unpacked).as_posix())


def _member_hash(archive: Path, name: str) -> str:
    import hashlib

    with zipfile.ZipFile(archive) as zf:
        return hashlib.sha256(zf.read(name)).hexdigest()


def _xml_same(a: Path, b: Path, names: list[str]) -> bool:
    return all(_member_hash(a, n) == _member_hash(b, n) for n in names)
