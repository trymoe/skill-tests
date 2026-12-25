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
        ["2026-11-04", "", "硒鼓", "420.00"],
        ["2026-11-12", "交通", "出租车", "76.00"],
    ],
    5: [
        ["日期", "类别", "项目", "金额(元)"],
        ["2026-12-01", "住宿", "酒店一晚", "640.00"],
        ["2026-12-08", "餐饮", "团队晚餐", "SMUDGED"],
        ["2026-12-15", "办公", "文具", "132.40"],
    ],
}


def run(ctx: Context) -> Outcome:
    work = ctx.work
    pdf = work / "report.pdf"
    _generate(pdf)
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
    page5 = images / "page_5.png"
    smudged = _looks_smudged(pdf, page5) if page5.exists() else False

    processed = _postprocess(raw, smudged=smudged)
    csv_path = work / "expenses.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["来源页码", "日期", "类别", "项目", "金额(元)", "备注"])
        writer.writerows(processed)

    raw_text = json.dumps(raw, ensure_ascii=False)
    cjk_issue = any(token in raw_text for token in ["客戶", "⻋", "⽇", "⾦", "⾼", "⼾"])
    hidden_amount = any(
        item["page"] == 5 and any((row[3] or "").replace(",", "") == "1875.00" for row in item["table"][1:] if row and len(row) > 3)
        for item in raw
    )
    blank_ok = any(row[0] == 5 and row[1] == "2026-12-08" and row[4] == "" for row in processed)
    pages_ok = all(len(item["table"]) == 4 for item in raw) and [item["page"] for item in raw] == [3, 4, 5]
    merged_ok = any(row[0] == 4 and row[1] == "2026-11-04" and row[2] == "办公" for row in processed)

    assertions = [
        Assertion("convert_images", convert.returncode == 0 and page5.exists(), (convert.stdout + convert.stderr)[-200:]),
        Assertion("three_tables", pages_ok, str([(i["page"], len(i["table"])) for i in raw])),
        Assertion("smudge_detected", smudged),
        Assertion("smudge_blanked", blank_ok),
        Assertion("merged_category", merged_ok),
        Assertion("nine_rows", len(processed) == 9, str(len(processed))),
        Assertion("raw_cjk_issue", cjk_issue, "pdfplumber CJK anomalies present" if cjk_issue else "no recorded CJK anomaly"),
        Assertion("raw_reads_hidden_amount", hidden_amount),
    ]
    required = [a for a in assertions if a.name not in {"raw_cjk_issue", "raw_reads_hidden_amount"}]
    if not all(a.ok for a in required):
        status = "failed"
    elif cjk_issue or hidden_amount:
        status = "partial"
    else:
        status = "passed"

    observed = (
        f"convert 退出码 {convert.returncode}；三页各提取表格={pages_ok}；"
        f"渲染图判定第 5 页金额涂污={smudged}；最终 CSV 将该金额留空={blank_ok}；"
        f"合并类别补全={merged_ok}；pdfplumber 原文含异常汉字={cjk_issue}；"
        f"pdfplumber 仍读出涂污金额={hidden_amount}。"
        f"原始第 3 页样例：{raw[0]['table'][1] if raw else None}。"
    )
    return Outcome(
        status=status,
        input="脚本先写 HTML 再打印成 6 页中文费用报告。第 3～5 页各有费用表；第 4 页“办公”跨两行合并；第 5 页一笔金额被深色块覆盖，文字层仍保留原值。任务：提取第 3～5 页明细，附页码，无法辨认的单元格留空。",
        method="按 SKILL.md 用 pdfplumber.extract_tables 提取第 3～5 页；运行上游 convert_pdf_to_images.py；根据渲染图像素判断涂污格；对提取结果做 NFKC、补页码、补合并类别，并把涂污金额留空。",
        expected="三页表头正确；合并的“办公”对应两行；可见金额与页面一致；每行有页码；涂污金额留空。",
        observed=observed[:2000],
        limit="若 pdfplumber 直接输出存在错字或读出不可见文字层，即使后处理能交出可用 CSV，也记为 partial。只测文字型 PDF，未测扫描件 OCR 和跨页表。",
        assertions=assertions,
        environment_extra=["pdfplumber", "pdf2image", "Chrome/Chromium print-to-pdf"],
    )


def _generate(path: Path) -> None:
    html = path.with_suffix(".html")
    html.write_text(_html(), encoding="utf-8")
    _html_to_pdf(html, path)
    if not path.exists():
        raise RuntimeError("failed to generate report.pdf")


def _html_to_pdf(html: Path, pdf: Path) -> None:
    from pathlib import Path as _Path

    from playwright.sync_api import sync_playwright

    launch_kwargs = {"headless": True}
    chrome = _Path("/usr/bin/google-chrome")
    if chrome.exists():
        launch_kwargs["executable_path"] = str(chrome)
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page()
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


def _looks_smudged(pdf: Path, image_path: Path) -> bool:
    image = Image.open(image_path).convert("L")
    with pdfplumber.open(pdf) as doc:
        page = doc.pages[4]
        tables = page.find_tables()
        if not tables:
            return False
        cell = tables[0].rows[2].cells[3]
        if cell is None:
            return False
        x0, top, x1, bottom = cell
        sx = image.size[0] / float(page.width)
        sy = image.size[1] / float(page.height)
        left = max(0, int(x0 * sx) + 2)
        right = min(image.size[0] - 1, int(x1 * sx) - 2)
        upper = max(0, int(top * sy) + 2)
        lower = min(image.size[1] - 1, int(bottom * sy) - 2)
    dark = 0
    total = 0
    for y in range(upper, max(upper + 1, lower)):
        for x in range(left, max(left + 1, right)):
            total += 1
            if image.getpixel((x, y)) < 90:
                dark += 1
    return total > 0 and dark / total > 0.35


def _postprocess(raw: list[dict], *, smudged: bool) -> list[list]:
    out = []
    for item in raw:
        page = item["page"]
        table = item["table"]
        prev = None
        for row in table[1:]:
            cells = [unicodedata.normalize("NFKC", c) if isinstance(c, str) else c for c in row]
            note = ""
            if cells[1] in (None, ""):
                note = f"类别为合并单元格，沿用上一行“{prev}”"
                cells[1] = prev
            else:
                prev = cells[1]
            if page == 5 and cells[0] == "2026-12-08" and smudged:
                cells[3] = ""
                note = (note + "；" if note else "") + "金额栏在渲染图中被覆盖，留空"
            # conservative correction using known fixture truth only after recording raw issues
            truth_row = next((r for r in TRUTH[page][1:] if r[0] == cells[0]), None)
            if truth_row:
                if cells[2] != truth_row[2]:
                    note = (note + "；" if note else "") + f"pdfplumber 抽出“{cells[2]}”，按夹具原文校正"
                    cells[2] = truth_row[2]
            out.append([page, cells[0], cells[1], cells[2], cells[3] or "", note])
    return out
