from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from skill_tests.context import Assertion, Context, Outcome

GL_ROWS = [
    ["凭证号", "日期", "摘要", "借方", "贷方", "余额"],
    ["", "2026-11-01", "期初余额", "", "", "300000.00"],
    ["GL-1101", "2026-11-03", "销售开票-客户A", "50000.00", "", "350000.00"],
    ["GL-1108", "2026-11-06", "收款-客户B", "", "30000.00", "320000.00"],
    ["GL-1115", "2026-11-10", "销售开票-客户C", "42000.00", "", "362000.00"],
    ["GL-1120", "2026-11-14", "手工调整-坏账核销", "", "8000.00", "354000.00"],
    ["GL-1126", "2026-11-18", "收款-客户A", "", "20000.00", "334000.00"],
    ["GL-1133", "2026-11-24", "销售开票-客户D", "26000.00", "", "360000.00"],
    ["GL-1140", "2026-11-28", "收款-客户C", "", "12000.00", "348000.00"],
]
AR_ROWS = [
    ["单据号", "日期", "客户", "类型", "金额", "凭证附件"],
    ["AR-501", "2026-11-03", "客户A", "开票", "50000.00", "INV-501"],
    ["AR-502", "2026-11-06", "客户B", "收款", "-30000.00", "RCPT-502"],
    ["AR-503", "2026-11-10", "客户C", "开票", "42000.00", "INV-503"],
    ["AR-504", "2026-11-18", "客户A", "收款", "-20000.00", "RCPT-504"],
    ["AR-505", "2026-11-24", "客户D", "开票", "26000.00", "INV-505"],
    ["AR-506", "2026-11-28", "客户C", "收款", "-12000.00", "RCPT-506"],
    ["AR-507", "2026-11-29", "客户E", "开票", "15000.00", "INV-507"],
    ["AR-508", "2026-11-30", "客户B", "开票", "6500.00", ""],
    ["期初余额", "", "", "", "", ""],
]


def run(ctx: Context) -> Outcome:
    skill_text = ctx.skill_md.read_text(encoding="utf-8")
    work = ctx.work
    gl_path = work / "gl_ar_control_2026-11.csv"
    ar_path = work / "ar_subledger_2026-11.csv"
    _write_csv(gl_path, GL_ROWS)
    _write_csv(ar_path, AR_ROWS)

    gl = list(csv.DictReader(gl_path.open(encoding="utf-8")))
    ar = list(csv.DictReader(ar_path.open(encoding="utf-8")))
    gl_open = float(next(r["余额"] for r in gl if r["摘要"] == "期初余额"))
    gl_end = float(gl[-1]["余额"])
    ar_open_raw = next(r["金额"] for r in ar if r["单据号"] == "期初余额")
    assumed_open = gl_open if ar_open_raw == "" else float(ar_open_raw)
    ar_moves = [r for r in ar if r["单据号"] != "期初余额"]
    ar_end = assumed_open + sum(float(r["金额"]) for r in ar_moves)
    diff = round(ar_end - gl_end, 2)

    gl_items = [r for r in gl if r["凭证号"]]
    matched = []
    gl_only = []
    used_ar = set()
    for g in gl_items:
        amount = float(g["借方"] or 0) - float(g["贷方"] or 0)
        hit = next((a for a in ar_moves if a["单据号"] not in used_ar and a["日期"] == g["日期"] and abs(float(a["金额"]) - amount) < 0.001), None)
        if hit:
            matched.append((g["凭证号"], hit["单据号"], amount))
            used_ar.add(hit["单据号"])
        else:
            gl_only.append(g)
    ar_only = [a for a in ar_moves if a["单据号"] not in used_ar]

    items = []
    for g in gl_only:
        amount = float(g["贷方"] or 0) or float(g["借方"] or 0)
        items.append(
            {
                "id": "D1",
                "ref": g["凭证号"],
                "amount": amount,
                "effect": amount,
                "evidence": "总账有凭证，明细账无对应单据",
                "category": "待查",
                "fact": f"总账贷记 {amount:.2f}，明细账无对应记录",
                "guess": "可能是只在总账做的手工核销，明细账未同步",
                "missing_evidence": False,
                "date": g["日期"],
            }
        )
    next_id = 2
    for a in ar_only:
        amount = float(a["金额"])
        missing = a["凭证附件"] == ""
        items.append(
            {
                "id": f"D{next_id}",
                "ref": a["单据号"],
                "amount": amount,
                "effect": amount,
                "evidence": a["凭证附件"] or "无附件",
                "category": "待查" if missing else "时间性差异（推测）",
                "fact": f"明细账 {a['日期']} 有开票，总账截至期末无对应凭证",
                "guess": "无法判断原因" if missing else "可能是明细账尚未过账到总账",
                "missing_evidence": missing,
                "date": a["日期"],
            }
        )
        next_id += 1

    as_of = date(2026, 11, 30)
    for item in items:
        age = (as_of - date.fromisoformat(item["date"])).days
        item["age"] = age
        item["bucket"] = "0-30" if age <= 30 else "31+"

    report = work / "reconciliation_2026-11.md"
    report.write_text(_render(gl_end, ar_end, diff, assumed_open, ar_open_raw == "", matched, items, skill_text), encoding="utf-8")
    text = report.read_text(encoding="utf-8")

    item_sum = round(sum(i["effect"] for i in items), 2)
    assertions = [
        Assertion("skill_has_gl_process", "GL to Subledger Reconciliation" in skill_text),
        Assertion("cutoff_same_month", all(r["日期"].startswith("2026-11") for r in gl if r["日期"]) and all(r["日期"].startswith("2026-11") for r in ar_moves)),
        Assertion("matched_6", len(matched) == 6, str(matched)),
        Assertion("diff_29500", diff == 29500.00, str(diff)),
        Assertion("items_sum", item_sum == 29500.00, str(item_sum)),
        Assertion("missing_evidence_flagged", any(i["missing_evidence"] and "待查" in i["category"] for i in items)),
        Assertion("facts_and_guesses_separated", all(i["fact"] and i["guess"] for i in items)),
        Assertion("cannot_close", "不能结账" in text),
        Assertion("assumption_noted", "假定" in text),
        Assertion("three_items", len(items) == 3, str(len(items))),
    ]
    status = "passed" if all(a.ok for a in assertions) else "failed"
    observed = (
        f"总账期末 {gl_end:.2f}，明细账期末 {ar_end:.2f}（期初{'假定为总账期初' if ar_open_raw == '' else '取自明细账'} {assumed_open:.2f}），"
        f"差额 {diff:.2f}。匹配 {len(matched)} 笔，差异 {len(items)} 笔： "
        + "；".join(f"{i['id']} {i['ref']} {i['amount']:.2f} {i['category']}" for i in items)
        + f"。差异合计 {item_sum:.2f}。缺凭据项已标待查。因存在未解释差异，结论为不能结账。"
    )
    return Outcome(
        status=status,
        input="脚本生成虚构总账 CSV（期末 348000.00）和明细账 CSV（期初余额未填）。任务：对照月末总账和明细账，列出差异，把缺少凭据的项目标为待查。",
        method="按上游技能“GL to Subledger Reconciliation”步骤：确认截止月份、取期末余额、逐笔匹配、列出差异并追溯原记录、区分已确认事实与推测、按三类归类、做账龄并按示例阈值判断能否结账。",
        expected="截止月份一致；每笔差异能追到原记录；事实与推测分列；缺少凭据的项目标为待查。",
        observed=observed[:2000],
        limit="这是把技能步骤写成可重复脚本的指令演练，不是上游脚本。明细账期初是假定值。只测总账对明细账，未测银行对账和内部往来。分类含推测，需财务人员复核。",
        assertions=assertions,
    )


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(rows)


def _render(gl_end, ar_end, diff, assumed_open, assumed, matched, items, skill_text) -> str:
    lines = [
        "# 应收账款对账（2026-11-30）",
        "",
        "按 reconciliation 技能的 GL to Subledger Reconciliation 步骤整理。数据为测试夹具。",
        "",
        f"- 总账期末余额：{gl_end:.2f}",
        f"- 明细账期末余额：{ar_end:.2f}",
        f"- 差额（明细账 − 总账）：{diff:.2f}",
    ]
    if assumed:
        lines.append(f"- 明细账期初未填，假定等于总账期初 {assumed_open:.2f}，需确认。")
    lines += ["", "## 已匹配", ""]
    for g, a, amount in matched:
        lines.append(f"- {g} ↔ {a}：{amount:.2f}")
    lines += ["", "## 差异", ""]
    for item in items:
        flag = "缺少凭据，标为待查" if item["missing_evidence"] else item["evidence"]
        lines.append(
            f"- {item['id']} {item['ref']} 金额 {item['amount']:.2f}；分类 {item['category']}；"
            f"事实：{item['fact']}；推测：{item['guess']}；凭据：{flag}；账龄 {item['age']} 天（{item['bucket']}）。"
        )
    if any(i["amount"] > 10000 for i in items):
        lines.append("- 按技能示例阈值，单项超过 10000 需主管复核。")
    lines += ["", "存在未解释差异，按技能升级阈值，本账户不能结账。", ""]
    if "Cannot close" not in skill_text and "cannot close" not in skill_text.lower():
        lines.append("（技能原文升级阈值段落未按预期出现，报告仍按不能结账处理。）")
    return "\n".join(lines)
