from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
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
    ["", "2026-11-30", "期末余额", "", "", "348000.00"],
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
    ["期初余额", "2026-11-01", "", "", "", ""],
    ["截止日", "2026-11-30", "", "", "", ""],
]


def run(ctx: Context) -> Outcome:
    skill_text = ctx.skill_md.read_text(encoding="utf-8")
    work = ctx.work
    gl_path = work / "gl_ar_control_2026-11.csv"
    ar_path = work / "ar_subledger_2026-11.csv"
    _write_csv(gl_path, GL_ROWS)
    _write_csv(ar_path, AR_ROWS)

    with gl_path.open(encoding="utf-8", newline="") as f:
        gl = list(csv.DictReader(f))
    with ar_path.open(encoding="utf-8", newline="") as f:
        ar = list(csv.DictReader(f))

    gl_open = Decimal(next(r["余额"] for r in gl if r["摘要"] == "期初余额"))
    gl_close = next(r for r in gl if r["摘要"] == "期末余额")
    gl_end = Decimal(gl_close["余额"])
    ar_open_raw = next(r["金额"] for r in ar if r["单据号"] == "期初余额")
    assumed = ar_open_raw == ""
    ar_open = gl_open if assumed else Decimal(ar_open_raw)
    ar_moves = [r for r in ar if r["单据号"] not in {"期初余额", "截止日"}]
    ar_end = ar_open + sum(Decimal(r["金额"]) for r in ar_moves)
    diff = ar_end - gl_end

    as_of = date(2026, 11, 30)
    gl_cutoff = date.fromisoformat(gl_close["日期"])
    ar_cutoff = date.fromisoformat(next(r["日期"] for r in ar if r["单据号"] == "截止日"))
    cutoff_ok = gl_cutoff == ar_cutoff == as_of and all(
        as_of.replace(day=1) <= date.fromisoformat(r["日期"]) <= as_of for r in gl + ar
    )

    gl_items = [r for r in gl if r["凭证号"]]
    matched = []
    gl_only = []
    used_ar = set()
    for g in gl_items:
        amount = Decimal(g["借方"] or 0) - Decimal(g["贷方"] or 0)
        hit = next((a for a in ar_moves if a["单据号"] not in used_ar and a["日期"] == g["日期"] and Decimal(a["金额"]) == amount), None)
        if hit:
            matched.append((g["凭证号"], hit["单据号"], amount))
            used_ar.add(hit["单据号"])
        else:
            gl_only.append(g)
    ar_only = [a for a in ar_moves if a["单据号"] not in used_ar]

    items = []
    for g in gl_only:
        amount = Decimal(g["贷方"] or 0) - Decimal(g["借方"] or 0)
        items.append(
            {
                "id": f"D{len(items) + 1}",
                "ref": g["凭证号"],
                "amount": amount,
                "evidence": "总账有凭证，明细账无对应单据",
                "category": "待查",
                "fact": f"总账{'贷记' if amount > 0 else '借记'} {abs(amount):.2f}，明细账无对应记录",
                "guess": "可能是只在总账做的手工核销，明细账未同步",
                "missing_evidence": False,
                "date": g["日期"],
            }
        )
    for a in ar_only:
        amount = Decimal(a["金额"])
        missing = a["凭证附件"] == ""
        items.append(
            {
                "id": f"D{len(items) + 1}",
                "ref": a["单据号"],
                "amount": amount,
                "evidence": a["凭证附件"] or "无附件",
                "category": "待查" if missing else "时间性差异（推测）",
                "fact": f"明细账 {a['日期']} 有{a['类型']}，总账截至期末无对应凭证",
                "guess": "无法判断原因" if missing else "可能是明细账尚未过账到总账",
                "missing_evidence": missing,
                "date": a["日期"],
            }
        )

    for item in items:
        age = (as_of - date.fromisoformat(item["date"])).days
        item["age"] = age
        item["bucket"] = "0-30" if age <= 30 else "31+"

    report = work / "reconciliation_2026-11.md"
    conclusion = _conclusion(diff) if cutoff_ok else "账表截止日不符合本次对账期间，无法判断能否结账。"
    report.write_text(_render(gl_end, ar_end, diff, ar_open, assumed, matched, items, conclusion), encoding="utf-8")
    text = report.read_text(encoding="utf-8")

    item_sum = sum(i["amount"] for i in items)
    process = skill_text.partition("### GL to Subledger Reconciliation")[2].split("### ", 1)[0]
    assertions = [
        Assertion("skill_has_gl_process", "as of period end" in process and "as of the same date" in process),
        Assertion("skill_close_rule", "Unreconciled difference | Any amount | Cannot close" in skill_text),
        Assertion("skill_review_rule", "Individual item amount | > $10,000 | Supervisor review" in skill_text),
        Assertion("same_cutoff", cutoff_ok, f"GL={gl_cutoff}, AR={ar_cutoff}"),
        Assertion("matched_6", len(matched) == 6, str([(g, a) for g, a, _ in matched])),
        Assertion("diff_29500", diff == 29500, str(diff)),
        Assertion("items_sum", item_sum == diff, str(item_sum)),
        Assertion("difference_refs", {i["ref"] for i in items} == {"GL-1120", "AR-507", "AR-508"} and len(items) == 3),
        Assertion("missing_evidence_flagged", any(
            i["ref"] == "AR-508" and i["missing_evidence"] and i["category"] == "待查" for i in items
        )),
        Assertion("facts_and_guesses_separated", all(
            i["ref"] in text and f"事实：{i['fact']}；推测：{i['guess']}" in text for i in items
        )),
        Assertion("cannot_close", "不能结账" in text),
        Assertion("supervisor_review", "需主管复核" in text),
        Assertion("assumption_noted", ("假定" in text) == assumed),
    ]
    if not all(a.ok for a in assertions):
        status = "failed"
    elif assumed or any("推测" in i["category"] for i in items):
        status = "partial"
    else:
        status = "passed"
    observed = (
        f"总账截止 {gl_cutoff}，期末 {gl_end:.2f}。明细账截止 {ar_cutoff}，期末 {ar_end:.2f}"
        f"（期初{'假定为总账期初' if assumed else '取自明细账'} {ar_open:.2f}）。"
        f"差额 {diff:.2f}。匹配 {len(matched)} 笔，差异 {len(items)} 笔。"
        + "，".join(f"{i['id']} {i['ref']} {i['amount']:.2f} {i['category']}" for i in items)
        + f"。差异合计 {item_sum:.2f}。{conclusion}"
    )
    return Outcome(
        status=status,
        input="生成虚构总账和明细账 CSV，明细账未填期初余额。核对月末账目并列出差异，把缺少凭据的项目标为待查。",
        method="核对两表截止日，按日期和金额逐笔匹配。列出差异、原记录、事实、推测和账龄，按技能示例阈值判断是否需主管复核及能否结账。",
        expected="两表均截止 2026-11-30。三笔差异可追溯，合计 29500，事实与推测分列，AR-508 缺凭据标为待查。存在未解释差额，不能结账。",
        observed=observed,
        limit="本次为指令演练。明细账期初余额依赖假定，差异归类含推测，需复核，最高评为 partial。只测总账对明细账。",
        assertions=assertions,
    )


def _conclusion(diff: Decimal) -> str:
    if diff:
        return "存在未解释差额，按技能示例阈值不能结账。"
    return "两账余额一致，未触发差额限制。"


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(rows)


def _render(gl_end, ar_end, diff, ar_open, assumed, matched, items, conclusion) -> str:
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
        lines.append(f"- 明细账期初未填，假定等于总账期初 {ar_open:.2f}，需确认。")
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
    if any(abs(i["amount"]) > 10000 for i in items):
        lines.append("- 按技能示例阈值，单项超过 10000 需主管复核。")
    lines += ["", conclusion, ""]
    return "\n".join(lines)
