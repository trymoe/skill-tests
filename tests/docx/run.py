from __future__ import annotations

import re
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Twips

from skill_tests.context import Assertion, Context, Outcome


def run(ctx: Context) -> Outcome:
    work = ctx.work
    original = work / "original.docx"
    _generate(original)
    before = ctx.sha256(original)
    copy = work / "copy.docx"
    copy.write_bytes(original.read_bytes())
    unpacked = work / "unpacked"
    with zipfile.ZipFile(copy) as zf:
        zf.extractall(unpacked)
    document_xml = unpacked / "word" / "document.xml"
    before_count = document_xml.read_text(encoding="utf-8").count("星河项目")

    skill = ctx.skill_checkout
    merge = ctx.run([ctx.python(), str(skill / "scripts" / "merge_runs.py"), str(unpacked)], cwd=skill)
    xml = document_xml.read_text(encoding="utf-8")
    after_merge = xml.count("星河项目")
    document_xml.write_text(xml.replace("星河项目", "远山项目"), encoding="utf-8")
    edited = work / "edited.docx"
    _repack(unpacked, edited)

    validate = ctx.run(
        [ctx.python(), str(skill / "scripts" / "office" / "validate.py"), str(edited), "--original", str(original)],
        cwd=skill,
    )
    pandoc = ctx.run(["pandoc", str(edited), "-t", "plain"])
    header_same = _member_hash(original, "word/header1.xml") == _member_hash(edited, "word/header1.xml")
    header_text = zipfile.ZipFile(edited).read("word/header1.xml").decode("utf-8")
    table_same = _table_sig(original) == _table_sig(edited)
    breaks_before = _page_breaks(original)
    breaks_after = _page_breaks(edited)
    after = ctx.sha256(original)
    body = zipfile.ZipFile(edited).read("word/document.xml").decode("utf-8")
    body_new = body.count("远山项目")
    body_old = body.count("星河项目")

    doc = Document(str(edited))
    header_para = doc.sections[0].header.paragraphs[0].text
    resaved = work / "edited_resaved.docx"
    doc.save(str(resaved))

    pdf_pages = None
    soffice = ctx.run(
        [ctx.python(), str(skill / "scripts" / "office" / "soffice.py"), "--headless", "--convert-to", "pdf", str(edited)],
        cwd=work,
        timeout=180,
    )
    pdf = work / "edited.pdf"
    if pdf.exists():
        info = ctx.run(["pdfinfo", str(pdf)])
        m = re.search(r"Pages:\s+(\d+)", info.stdout)
        pdf_pages = int(m.group(1)) if m else None
        ctx.run(["pdftoppm", "-jpeg", "-r", "80", str(pdf), str(work / "page")])

    assertions = [
        Assertion("merge_runs", merge.returncode == 0, (merge.stdout + merge.stderr)[-200:]),
        Assertion("split_run_merged", before_count < 4 and after_merge == 4, f"{before_count}->{after_merge}"),
        Assertion("body_replaced", body_new == 4 and body_old == 0, f"new={body_new} old={body_old}"),
        Assertion("validate", validate.returncode == 0 and "PASSED" in (validate.stdout + validate.stderr), (validate.stdout + validate.stderr)[-200:]),
        Assertion("pandoc", pandoc.returncode == 0 and pandoc.stdout.count("远山项目") >= 4 and "星河项目" not in pandoc.stdout),
        Assertion("header_kept", header_same and "星河项目" in header_text),
        Assertion("table_kept", table_same),
        Assertion("page_break_kept", breaks_before == 1 and breaks_after == 1),
        Assertion("original_unchanged", before == after),
        Assertion("editable", resaved.exists() and "远山项目" in "".join(p.text for p in Document(str(resaved)).paragraphs)),
        Assertion("header_python_docx", "星河项目" in header_para),
        Assertion("rendered_two_pages", pdf_pages == 2, f"pages={pdf_pages} soffice={soffice.returncode}"),
    ]
    status = "passed" if all(a.ok for a in assertions) else "failed"
    observed = (
        f"merge 前连续“星河项目”{before_count} 处，merge 后 {after_merge} 处；"
        f"正文替换后远山项目 {body_new}、星河项目 {body_old}；validate 退出码 {validate.returncode}；"
        f"页眉保持={header_same}；表格结构保持={table_same}；分页符 {breaks_before}->{breaks_after}；"
        f"原稿哈希不变={before == after}；渲染页数={pdf_pages}。"
    )
    return Outcome(
        status=status,
        input="脚本生成 2 页文档：页眉含“星河项目”，正文 4 处项目名（1 处拆成两个 run），1 个 4×3 表格，1 个分页符。任务：在副本中把项目名称换成“远山项目”，保留表格和页眉。",
        method="按上游编辑流程：复制、解包、merge_runs.py、只改正文 XML、重新打包；validate.py --original；pandoc 读正文；比对页眉、表格、分页和原稿哈希；soffice 转 PDF；python-docx 打开另存。",
        expected="正文 4 处均改为“远山项目”；表格、页眉、分页不变；原稿不变；文件可再编辑；校验通过。",
        observed=observed,
        limit="按“保留页眉”只改正文，页眉仍是旧名称。未测修订、批注和 .doc。未在 Microsoft Word 中打开。",
        assertions=assertions,
        environment_extra=["python-docx", "pandoc"],
    )


def _generate(path: Path) -> None:
    doc = Document()
    section = doc.sections[0]
    section.header.paragraphs[0].text = "星河项目 · 项目计划书"
    doc.add_heading("星河项目计划书", level=1)
    p = doc.add_paragraph()
    p.add_run("本计划书适用于星")
    p.add_run("河")
    p.add_run("项目的实施阶段。")
    doc.add_paragraph("项目名称：星河项目。下文表格列出主要阶段。")
    table = doc.add_table(rows=4, cols=3)
    data = [["阶段", "负责人", "计划完成"], ["需求确认", "角色甲", "2026-10-10"], ["开发", "角色乙", "2026-11-20"], ["验收", "角色丙", "2026-12-15"]]
    for i, row in enumerate(data):
        for j, val in enumerate(row):
            table.cell(i, j).text = val
            table.cell(i, j).width = Twips(3000)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    doc.add_heading("附录：风险说明", level=2)
    doc.add_paragraph("星河项目的主要风险是第三方接口延期。")
    doc.save(str(path))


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


def _table_sig(path: Path) -> tuple:
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    m = re.search(r"<w:tbl[\s>].*?</w:tbl>", xml, re.S)
    if not m:
        return ()
    t = m.group(0)
    return (
        re.findall(r"<w:gridCol[^/]*/>", t),
        len(re.findall(r"<w:tc[ >]", t)),
        re.sub(r"<[^>]+>", "", t),
    )


def _page_breaks(path: Path) -> int:
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    return len(re.findall(r'w:type="page"', xml))
