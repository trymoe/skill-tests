from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from skill_tests.context import Assertion, Context, Outcome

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
    summary = _read_summary(merged)
    unique_rows = load_workbook(merged, data_only=True)["合并去重"].max_row - 1
    dup_rows = load_workbook(merged, data_only=True)["重复订单"].max_row - 1
    raw_ok = _raw_sheets_match(work, merged)
    hashes_after = {name: ctx.sha256(work / name) for name in SOURCES}

    modified = work / "merged_modified.xlsx"
    wb = load_workbook(merged)
    ws = wb["合并去重"]
    for row in ws.iter_rows(min_row=2):
        if row[0].value == "A001":
            row[3].value = 1300.0
    wb.save(modified)
    recalc2 = _recalculate(ctx, modified)
    summary2 = _read_summary(modified)
    formula_kept = str(load_workbook(modified)["按月汇总"]["C2"].value).startswith("=")

    expected_first = {
        "2026-10": (4, 3440.5),
        "2026-11": (3, 3370.0),
        "2026-12": (3, 4735.0),
        "合计": (10, 11545.5),
    }
    expected_second = dict(expected_first)
    expected_second["2026-10"] = (4, 3540.5)
    expected_second["合计"] = (10, 11645.5)

    assertions = [
        Assertion("recalc_success", recalc.get("total_formulas") == 8, json.dumps(recalc, ensure_ascii=False)),
        Assertion("unique_10", unique_rows == 10, str(unique_rows)),
        Assertion("dup_3", dup_rows == 3, str(dup_rows)),
        Assertion("summary_match", _summary_eq(summary, expected_first), str(summary)),
        Assertion("raw_sheets", raw_ok),
        Assertion("sources_unchanged", hashes_before == hashes_after),
        Assertion("recalc_after_edit", recalc2.get("total_formulas") == 8, json.dumps(recalc2, ensure_ascii=False)),
        Assertion("summary_after_edit", _summary_eq(summary2, expected_second), str(summary2)),
        Assertion("formula_kept", formula_kept),
    ]
    status = "passed" if all(a.ok for a in assertions) else "failed"
    observed = (
        f"recalc={recalc}；去重 {unique_rows} 行、重复 {dup_rows} 行；"
        f"首次汇总 {summary}；改 A001 后 {summary2}；公式保留={formula_kept}；"
        f"原始页一致={raw_ok}；源文件哈希不变={hashes_before == hashes_after}。"
    )
    return Outcome(
        status=status,
        coverage="跨文件去重、按月汇总、保留原始页和修改后的公式重算",
        input="脚本生成三份销售表，共 13 行，其中 3 个订单号跨文件重复。任务：合并、按订单号去重、保留原始页、按月汇总实收金额。",
        method="用 openpyxl 写出原始页、合并去重页、重复订单页，以及 COUNTIF/SUMIF/SUM 公式汇总页；运行上游 recalc.py；独立核对行数与金额；把 A001 从 1200 改为 1300 后再次重算。",
        expected="去重后 10 行；2026-10/11/12 金额为 3440.5、3370、4735，合计 11545.5；改 A001 后 10 月为 3540.5，合计 11645.5。",
        observed=observed,
        limit="只测小样本去重和按月汇总；未测混乱日期、跨表引用、图表和 xlsm。重算依赖 LibreOffice，未在 Microsoft Excel 中验证。绿色 recalc 只说明公式能算出值。",
        assertions=assertions,
        environment_extra=["openpyxl"],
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
    mapping = [("sales_east.xlsx", "原始_华东"), ("sales_south.xlsx", "原始_华南"), ("sales_north.xlsx", "原始_华北")]
    wb = Workbook()
    wb.remove(wb.active)
    all_rows = []
    for fn, sheet in mapping:
        src = load_workbook(work / fn).active
        ws = wb.create_sheet(sheet)
        for row in src.iter_rows(values_only=True):
            ws.append(list(row))
        for r in src.iter_rows(min_row=2, values_only=True):
            all_rows.append((fn,) + tuple(r))
    seen = {}
    dupes = []
    for r in all_rows:
        if r[1] in seen:
            dupes.append(r)
        else:
            seen[r[1]] = r
    merged_rows = sorted(seen.values(), key=lambda r: r[1])
    ws = wb.create_sheet("合并去重")
    ws.append(["订单号", "日期", "地区", "实收金额", "月份", "来源文件"])
    for r in merged_rows:
        d = datetime.strptime(str(r[2])[:10], "%Y-%m-%d") if not hasattr(r[2], "strftime") else r[2]
        if hasattr(r[2], "strftime") and not isinstance(r[2], str):
            d = r[2]
            month = d.strftime("%Y-%m")
            date_val = d
        else:
            month = d.strftime("%Y-%m")
            date_val = d
        ws.append([r[1], date_val, r[3], r[4], month, r[0]])
    n = len(merged_rows) + 1
    wd = wb.create_sheet("重复订单")
    wd.append(["订单号", "日期", "地区", "实收金额", "来源文件"])
    for r in dupes:
        wd.append([r[1], r[2], r[3], r[4], r[0]])
    sm = wb.create_sheet("按月汇总")
    sm.append(["月份", "订单数", "实收金额合计"])
    months = sorted({(r[2].strftime("%Y-%m") if hasattr(r[2], "strftime") and not isinstance(r[2], str) else str(r[2])[:7]) for r in merged_rows})
    # months from written 合并去重 sheet to stay consistent
    months = sorted({load_cell_month(ws, i) for i in range(2, n + 1)})
    for i, m in enumerate(months, start=2):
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


def load_cell_month(ws, row: int) -> str:
    return str(ws.cell(row, 5).value)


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


def _read_summary(path: Path) -> dict[str, tuple[int, float]]:
    wb = load_workbook(path, data_only=True)
    out = {}
    for month, count, total in wb["按月汇总"].iter_rows(min_row=2, max_col=3):
        if not month.value:
            continue
        for cell in (count, total):
            if type(cell.value) not in (int, float):
                raise ValueError(f"{path.name} 按月汇总!{cell.coordinate} 缺少有效的公式计算值，实际值为 {cell.value!r}")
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


def _raw_sheets_match(work: Path, merged: Path) -> bool:
    wb = load_workbook(merged, data_only=True)
    pairs = [("sales_east.xlsx", "原始_华东"), ("sales_south.xlsx", "原始_华南"), ("sales_north.xlsx", "原始_华北")]
    for fn, sheet in pairs:
        a = list(load_workbook(work / fn).active.iter_rows(values_only=True))
        b = list(wb[sheet].iter_rows(values_only=True))
        if a != b:
            return False
    return True
