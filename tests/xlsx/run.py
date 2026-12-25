from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formula import Tokenizer
from openpyxl.styles import Font

from skill_tests.context import Assertion, Context, Outcome

RAW_SHEETS = {"sales_east.xlsx": "原始_华东", "sales_south.xlsx": "原始_华南", "sales_north.xlsx": "原始_华北"}
SOURCES = {
    "sales_east.xlsx": [
        ("A001", "2026-10-03", "华东", 1200.0),
        ("A002", "2026-10-15", "华东", 800.5),
        ("A003", "2026-11-02", "华东", 1500.0),
        ("A004", "2026-11-20", "华东", 640.0),
        ("A005", "2026-12-05", "华东", 2100.0),
    ],
    "sales_south.xlsx": [
        ("A003", "2026-11-02", "华东", 1500.0),
        ("B001", "2026-10-08", "华南", 990.0),
        ("B002", "2026-11-11", "华南", 1230.0),
        ("B003", "2026-12-18", "华南", 760.0),
    ],
    "sales_north.xlsx": [
        ("B002", "2026-11-11", "华南", 1230.0),
        ("C001", "2026-10-22", "华北", 450.0),
        ("C002", "2026-12-01", "华北", 1875.0),
        ("A005", "2026-12-05", "华东", 2100.0),
    ],
}


def run(ctx: Context) -> Outcome:
    work = ctx.work
    hashes_before = {}
    for name, rows in SOURCES.items():
        path = work / name
        _write_source(path, rows)
        hashes_before[name] = ctx.sha256(path)

    merged = work / "merged.xlsx"
    _merge(work, merged)
    recalc = _recalculate(ctx, merged)
    cached = load_workbook(merged, data_only=True)
    summary = _read_summary(cached, merged.name)
    unique_ok, dup_ok = _orders_match(cached)
    raw_ok = _raw_sheets_match(work, cached)
    hashes_after = {name: ctx.sha256(work / name) for name in SOURCES}

    modified = work / "merged_modified.xlsx"
    wb = load_workbook(merged)
    edits = {"A001": 1300.0, "A003": 1700.0, "A005": 2400.0}
    for row in wb["合并去重"].iter_rows(min_row=2):
        if row[0].value in edits:
            row[3].value = edits[row[0].value]
    wb.save(modified)
    recalc2 = _recalculate(ctx, modified)
    summary2 = _read_summary(load_workbook(modified, data_only=True), modified.name)
    formula_kept = _has_formulas(wb) and _has_formulas(load_workbook(modified))

    expected_first = {
        "2026-10": (4, 3440.5),
        "2026-11": (3, 3370.0),
        "2026-12": (3, 4735.0),
        "合计": (10, 11545.5),
    }
    expected_second = {
        "2026-10": (4, 3540.5),
        "2026-11": (3, 3570.0),
        "2026-12": (3, 5035.0),
        "合计": (10, 12145.5),
    }

    assertions = [
        Assertion("recalc_success", recalc.get("total_formulas") == 8, json.dumps(recalc, ensure_ascii=False)),
        Assertion("unique_10", unique_ok),
        Assertion("dup_3", dup_ok),
        Assertion("summary_match", _summary_eq(summary, expected_first), str(summary)),
        Assertion("raw_sheets", raw_ok),
        Assertion("sources_unchanged", hashes_before == hashes_after),
        Assertion("recalc_after_edit", recalc2.get("total_formulas") == 8, json.dumps(recalc2, ensure_ascii=False)),
        Assertion("summary_after_edit", _summary_eq(summary2, expected_second), str(summary2)),
        Assertion("formula_kept", formula_kept),
    ]
    status = "passed" if all(a.ok for a in assertions) else "failed"
    observed = (
        f"recalc={recalc}；去重订单逐行一致={unique_ok}，重复订单逐行一致={dup_ok}；"
        f"首次汇总 {summary}；三个月各改一笔后 {summary2}；公式保留={formula_kept}；"
        f"原始页一致={raw_ok}；源文件哈希不变={hashes_before == hashes_after}。"
    )
    return Outcome(
        status=status,
        coverage="跨文件去重、按月汇总、保留原始页和修改后的公式重算",
        input="脚本生成三份销售表，共 13 行，其中 3 个订单号跨文件重复。任务：合并、按订单号去重、保留原始页、按月汇总实收金额。",
        method="用 openpyxl 写出原始页、合并去重页、重复订单页及 COUNTIF/SUMIF/SUM 公式汇总页。运行上游 recalc.py，逐行核对订单、来源和汇总。将 A001、A003、A005 的金额分别增加 100、200、300 后再次重算。",
        expected="去重订单 10 行，重复订单 3 行。10、11、12 月金额为 3440.5、3370、4735，合计 11545.5。修改后各月为 3540.5、3570、5035，合计 12145.5。",
        observed=observed,
        limit="只测小样本去重和按月汇总；未测混乱日期、跨表引用、图表和 xlsm。重算依赖 LibreOffice，未在 Microsoft Excel 中验证。绿色 recalc 只说明公式能算出值。",
        assertions=assertions,
    )


def _write_source(path: Path, rows: list[tuple]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "销售"
    ws.append(["订单号", "日期", "地区", "实收金额"])
    for row in rows:
        ws.append(list(row))
    wb.save(path)


def _merge(work: Path, dest: Path) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    seen = {}
    dupes = []
    for fn, sheet in RAW_SHEETS.items():
        rows = load_workbook(work / fn).active.values
        ws = wb.create_sheet(sheet)
        ws.append(next(rows))
        for row in rows:
            ws.append(row)
            if row[0] in seen:
                dupes.append((*row, fn))
            else:
                seen[row[0]] = (*row, fn)
    ws = wb.create_sheet("合并去重")
    ws.append(["订单号", "日期", "地区", "实收金额", "月份", "来源文件"])
    months = set()
    for order, day, region, amount, source in sorted(seen.values()):
        day = datetime.fromisoformat(day)
        month = day.strftime("%Y-%m")
        months.add(month)
        ws.append([order, day, region, amount, month, source])
    n = ws.max_row
    wd = wb.create_sheet("重复订单")
    wd.append(["订单号", "日期", "地区", "实收金额", "来源文件"])
    for row in dupes:
        wd.append(row)
    sm = wb.create_sheet("按月汇总")
    sm.append(["月份", "订单数", "实收金额合计"])
    for i, m in enumerate(sorted(months), start=2):
        sm.cell(i, 1, m)
        sm.cell(i, 2, f"=COUNTIF(合并去重!$E$2:$E${n},A{i})")
        sm.cell(i, 3, f"=SUMIF(合并去重!$E$2:$E${n},A{i},合并去重!$D$2:$D${n})")
    last = len(months) + 1
    sm.cell(last + 1, 1, "合计")
    sm.cell(last + 1, 2, f"=SUM(B2:B{last})")
    sm.cell(last + 1, 3, f"=SUM(C2:C{last})")
    for s in wb.worksheets:
        for c in s[1]:
            c.font = Font(name="Arial", bold=True)
    wb.save(dest)


def _recalculate(ctx: Context, path: Path) -> dict:
    scripts = ctx.skill_checkout / "scripts"
    proc = ctx.run([ctx.python(), str(scripts / "recalc.py"), str(path), "90"], cwd=scripts, timeout=180)
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        report = None
    if (
        proc.returncode or not isinstance(report, dict) or "error" in report
        or report.get("status") != "success" or report.get("total_errors") != 0 or report.get("not_computed")
    ):
        detail = (proc.stdout + "\n" + proc.stderr).strip() or "无输出"
        raise RuntimeError(f"{path.name} 重算失败，recalc.py 退出码 {proc.returncode}，{detail}")
    return report


def _read_summary(wb: Workbook, filename: str) -> dict[str, tuple[int, float]]:
    out = {}
    for month, count, total in wb["按月汇总"].iter_rows(min_row=2, max_col=3):
        if month.value is None and count.value is None and total.value is None:
            continue
        if not month.value or str(month.value) in out:
            raise ValueError(f"{filename} 按月汇总!{month.coordinate} 月份或合计缺失或重复，实际值为 {month.value!r}")
        for cell in (count, total):
            if type(cell.value) not in (int, float):
                raise ValueError(f"{filename} 按月汇总!{cell.coordinate} 缺少有效的公式计算值，实际值为 {cell.value!r}")
        out[str(month.value)] = (count.value, total.value)
    return out


def _summary_eq(got: dict, expected: dict) -> bool:
    if set(got) != set(expected):
        return False
    for key, (count, amount) in expected.items():
        g_count, g_amount = got[key]
        if g_count != count or abs(g_amount - amount) > 0.001:
            return False
    return True


def _orders_match(wb: Workbook) -> tuple[bool, bool]:
    rows = [(*row, name) for name, part in SOURCES.items() for row in part]
    first = {}
    for row in rows:
        first.setdefault(row[0], row)
    unique = Counter((order, datetime.fromisoformat(day), region, amount, day[:7], name)
                     for order, day, region, amount, name in first.values())
    duplicates = Counter(rows) - Counter(first.values())
    return (
        Counter(wb["合并去重"].iter_rows(min_row=2, values_only=True)) == unique,
        Counter(wb["重复订单"].iter_rows(min_row=2, values_only=True)) == duplicates,
    )


def _has_formulas(wb: Workbook) -> bool:
    return all(
        cell.data_type == "f" and any(token.subtype == "RANGE" for token in Tokenizer(cell.value).items)
        for row in wb["按月汇总"].iter_rows(min_row=2, min_col=2, max_col=3)
        for cell in row
    )


def _raw_sheets_match(work: Path, wb: Workbook) -> bool:
    for fn, sheet in RAW_SHEETS.items():
        a = list(load_workbook(work / fn).active.iter_rows(values_only=True))
        b = list(wb[sheet].iter_rows(values_only=True))
        if a != b:
            return False
    return True
