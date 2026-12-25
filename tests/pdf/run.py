from __future__ import annotations

import csv
import json
import unicodedata
from pathlib import Path

import pdfplumber
from PIL import Image

from skill_tests.context import Assertion, Context, Outcome

TRUTH = {
    3: [
        ["日期", "类别", "项目", "金额(元)"],
        ["2026-10-02", "交通", "高铁票", "553.00"],
        ["2026-10-05", "住宿", "酒店两晚", "1,280.00"],
        ["2026-10-09", "餐饮", "客户午餐", "436.50"],
    ],
    4: [
        ["日期", "类别", "项目", "金额(元)"],
        ["2026-11-03", "办公", "打印纸", "89.00"],
        ["2026-11-04", "办公", "硒鼓", "420.00"],
        ["2026-11-12", "交通", "出租车", "76.00"],
    ],
    5: [
        ["日期", "类别", "项目", "金额(元)"],
        ["2026-12-01", "住宿", "酒店一晚", "640.00"],
        ["2026-12-08", "餐饮", "团队晚餐", ""],
        ["2026-12-15", "办公", "文具", "132.40"],
    ],
}


def run(ctx: Context) -> Outcome:
    work = ctx.work
    pdf = work / "report.pdf"
    _generate(ctx, pdf)
    raw = _extract(pdf)
    (work / "raw_extract.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")

    skill = ctx.skill_checkout
    images = work / "pages_img"
    images.mkdir()
    convert = ctx.run(
        [ctx.python(), str(skill / "scripts" / "convert_pdf_to_images.py"), str(pdf), str(images)],
        cwd=skill,
        timeout=120,
    )
    smudges = _smudged_cells(pdf, images) if convert.returncode == 0 else set()
    processed = _postprocess(raw, smudges)
    csv_path = work / "expenses.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["来源页码", "日期", "类别", "项目", "金额(元)", "备注"])
        writer.writerows(processed)

    pages_ok = [item["page"] for item in raw] == list(TRUTH) and all(
        len(item["table"]) == 4 and all(len(row) == 4 for row in item["table"]) for item in raw
    )
    headers_ok = pages_ok and all(
        [_normalize(c) for c in item["table"][0]] == TRUTH[item["page"]][0] for item in raw
    )
    row_count, mismatch = _check_csv(csv_path)

    corrected = sum(
        1 for item in raw for row in item["table"] for cell in row if cell and _normalize(cell) != cell
    )
    hidden_amount = any(
        (item["page"], i) in smudges and len(row) == 4 and row[3]
        for item in raw for i, row in enumerate(item["table"][1:], 1)
    )
    assertions = [
        Assertion("convert_images", convert.returncode == 0, (convert.stdout + convert.stderr)[-200:]),
        Assertion("three_tables", pages_ok, str([(i["page"], len(i["table"])) for i in raw])),
        Assertion("headers", headers_ok),
        Assertion("smudge_detected", smudges == {(5, 2)}, str(sorted(smudges))),
        Assertion("csv_matches_all_cells", not mismatch, mismatch),
    ]
    observations = [
        Assertion("raw_glyphs_match", corrected == 0, f"{corrected} 个单元格需规范化字形"),
        Assertion("raw_masked_amount_blank", not hidden_amount),
    ]

    masks = "、".join(f"第 {p} 页第 {i} 行" for p, i in sorted(smudges)) or "未检出"
    observed = (
        f"图片转换退出码 {convert.returncode}，三页表格结构与表头{'正确' if headers_ok else '异常'}。"
        f"遮挡位置为{masks}。最终 CSV 共 {row_count} 行明细，"
        f"{mismatch or '表头与六列明细逐格一致，遮挡金额已留空'}。"
        f"原始提取有 {corrected} 个单元格需规范化字形，文字层{'仍可' if hidden_amount else '未'}读出遮挡金额。"
    )
    return Outcome(
        status="passed" if all(a.ok for a in assertions) else "failed",
        coverage="文字型 PDF 的上游转图、表格提取、合并行处理与遮挡金额留空",
        input="生成 6 页中文费用报告。第 3～5 页各有费用表，第 4 页“办公”跨两行，第 5 页一笔金额被遮挡但文字层仍有数值。提取明细并附页码，无法辨认的金额留空。",
        method="运行上游 convert_pdf_to_images.py 转图。测试代码用 pdfplumber 提取表格，按渲染图识别遮挡金额，规范化字形并补全合并类别。回读 CSV 逐格核对。",
        expected="三页表头和 CSV 表头正确，9 行的页码、日期、类别、项目、金额与备注逐格一致，遮挡金额留空且不写入备注。",
        observed=observed,
        limit="原始文字层可能包含不可见金额。按本例的深色遮挡做图像复核后才交付 CSV。未测其他遮挡样式、扫描件 OCR 和跨页表。",
        assertions=assertions,
        observations=observations,
    )


def _check_csv(path: Path) -> tuple[int, str]:
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
        rows = list(reader)
    if header != ["来源页码", *TRUTH[3][0], "备注"]:
        return len(rows), "CSV 表头不符"
    notes = {(4, 2): "合并类别沿用上一行“办公”", (5, 2): "金额被遮挡，留空"}
    expected = [
        [str(page), *row, notes.get((page, i), "")]
        for page, table in TRUTH.items() for i, row in enumerate(table[1:], 1)
    ]
    if len(rows) != len(expected):
        return len(rows), f"预期 {len(expected)} 行明细"
    for i, (actual, wanted) in enumerate(zip(rows, expected), 1):
        if actual != wanted:
            return len(rows), f"第 {i} 行明细与预期不符"
    return len(rows), ""


def _generate(ctx: Context, pdf: Path) -> None:
    from playwright.sync_api import sync_playwright

    html = pdf.with_suffix(".html")
    html.write_text(_html(), encoding="utf-8")
    with sync_playwright() as p:
        browser = ctx.launch_chromium(p)
        page = browser.new_page(offline=ctx.offline)
        page.goto(html.resolve().as_uri(), wait_until="load")
        page.pdf(path=str(pdf), format="A4", print_background=True)
        browser.close()


def _html() -> str:
    def rows(page: int, merge: bool = False, smudge: bool = False) -> str:
        data = TRUTH[page]
        out = ["<table>"]
        out.append("<tr>" + "".join(f"<th>{c}</th>" for c in data[0]) + "</tr>")
        body = data[1:]
        for i, row in enumerate(body):
            cells = []
            for j, val in enumerate(row):
                text = "1,875.00" if smudge and i == 1 and j == 3 else val
                cls = ' class="smudge"' if smudge and i == 1 and j == 3 else ""
                if merge and i == 0 and j == 1:
                    cells.append(f'<td rowspan="2">{text}</td>')
                elif merge and i == 1 and j == 1:
                    continue
                else:
                    cells.append(f"<td{cls}>{text}</td>")
            out.append("<tr>" + "".join(cells) + "</tr>")
        out.append("</table>")
        return "\n".join(out)

    return f"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 20mm; }}
body {{ font-family: "Noto Sans CJK SC", "Noto Sans CJK", sans-serif; }}
.page {{ page-break-after: always; break-after: page; position: relative; height: 250mm; }}
table {{ border-collapse: collapse; margin-top: 10mm; }}
td, th {{ border: 1px solid #000; padding: 6px 10px; font-size: 12pt; }}
th {{ background: #ddd; }}
.smudge {{ background: #555; color: #555; }}
</style></head><body>
<div class="page"><h1>2026 年第四季度费用报告</h1><p>编制：测试部门（虚构数据）</p></div>
<div class="page"><h2>一、概述</h2><p>本报告汇总 10 月至 12 月的费用明细，明细见第 3 至 5 页。</p></div>
<div class="page"><h2>二、费用明细（十月）</h2>{rows(3)}</div>
<div class="page"><h2>二、费用明细（十一月）</h2>{rows(4, merge=True)}</div>
<div class="page"><h2>二、费用明细（十二月）</h2>{rows(5, smudge=True)}<p>注：12 月 8 日团队晚餐金额一栏被涂污，无法辨认。</p></div>
<div class="page"><h2>三、附录</h2><p>附录：报销制度摘要。</p></div>
</body></html>
"""


def _extract(pdf: Path) -> list[dict]:
    rows = []
    with pdfplumber.open(pdf) as doc:
        for page_no in (3, 4, 5):
            tables = doc.pages[page_no - 1].extract_tables()
            if not tables:
                rows.append({"page": page_no, "table": []})
            else:
                rows.append({"page": page_no, "table": tables[0]})
    return rows


def _smudged_cells(pdf: Path, images: Path) -> set[tuple[int, int]]:
    smudges = set()
    with pdfplumber.open(pdf) as doc:
        for page_no in (3, 4, 5):
            page = doc.pages[page_no - 1]
            tables = page.find_tables()
            if not tables:
                continue
            with Image.open(images / f"page_{page_no}.png") as source:
                image = source.convert("L")
            sx, sy = image.width / float(page.width), image.height / float(page.height)
            for i, row in enumerate(tables[0].rows[1:], 1):
                if len(row.cells) != 4 or row.cells[3] is None:
                    continue
                x0, top, x1, bottom = row.cells[3]
                # Exclude grid lines when measuring the fraction of dark pixels.
                box = (int(x0 * sx) + 2, int(top * sy) + 2, int(x1 * sx) - 2, int(bottom * sy) - 2)
                histogram = image.crop(box).histogram()
                if sum(histogram[:90]) > 0.35 * sum(histogram):
                    smudges.add((page_no, i))
    return smudges


# NFKC leaves the simplified cart radical and traditional door glyph unchanged.
GLYPHS = str.maketrans("⻋戶", "车户")


def _normalize(cell: str | None) -> str:
    return unicodedata.normalize("NFKC", cell or "").translate(GLYPHS)


def _postprocess(raw: list[dict], smudges: set[tuple[int, int]]) -> list[list]:
    out = []
    for item in raw:
        page = item["page"]
        previous = ""
        for i, row in enumerate(item["table"][1:], 1):
            if len(row) != 4:
                continue  # The table shape assertion rejects malformed rows.
            day, category, project, amount = map(_normalize, row)
            notes = []
            if row[1] is None:
                category = previous
                notes.append(f"合并类别沿用上一行“{category}”")
            previous = category
            if (page, i) in smudges:
                amount = ""
                notes.append("金额被遮挡，留空")
            out.append([page, day, category, project, amount, "，".join(notes)])
    return out
