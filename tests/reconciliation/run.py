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
    ["AR-508", "2026-11-30", "客户B", "开票", "6500.00", "INV-508"],
    ["期初余额", "2026-11-01", "", "", "300000.00", ""],
    ["截止日", "2026-11-30", "", "", "", ""],
]
EXPECTED_MATCHES = [
    ("GL-1101", "AR-501", 50000),
    ("GL-1108", "AR-502", -30000),
    ("GL-1115", "AR-503", 42000),
    ("GL-1126", "AR-504", -20000),
    ("GL-1133", "AR-505", 26000),
    ("GL-1140", "AR-506", -12000),
]


def run(ctx: Context) -> Outcome:
    skill_text = ctx.skill_md.read_text(encoding="utf-8")
    process = skill_text.partition("### GL to Subledger Reconciliation")[2].split("### ", 1)[0]
    assertions = [
        Assertion("skill_has_gl_process", "as of period end" in process and "as of the same date" in process),
        Assertion("skill_close_rule", "Unreconciled difference | Any amount | Cannot close" in skill_text),
        Assertion("skill_review_rule", "Individual item amount | > $10,000 | Supervisor review" in skill_text),
    ]
    observations = []
    for case, label, missing_opening, missing_receipt in [
        ("complete", "资料齐全", False, False),
        ("no_opening", "缺期初", True, False),
        ("no_receipt", "缺凭据", False, True),
        ("both_missing", "两者都缺", True, True),
    ]:
        work = ctx.work / case
        work.mkdir()
        checks, observed = _exercise(work, missing_opening, missing_receipt)
        assertions.extend(Assertion(f"{case}.{key}", ok) for key, ok in checks.items())
        observations.append(f"{label}时，{observed}")
    return Outcome(
        status="passed" if all(a.ok for a in assertions) else "failed",
        input="虚构 2026 年 11 月总账与应收明细账。分别提供完整数据、缺明细账期初、缺 AR-508 凭据和两者都缺的输入。",
        method="按技能说明核对截止日，按日期和金额逐笔匹配。分别计算本期交易净差额与期末余额差额，回读四份报告，逐笔比对六组匹配单号与金额，核对凭据、事实和推测。逐行核对余额、差额、主管复核要求与结账结论，拒绝重复或矛盾的结论。",
        expected="两账均截止 2026-11-30，匹配 6 笔，3 笔未匹配交易合计 29500。期初已知时明细账期末 377500，较总账多 29500。缺期初时不得推算期末余额和差额。缺凭据须明示，原因未证实须待查，需主管复核且不能结账。",
        observed="".join(observations),
        coverage="总账与应收明细账对账，交叉检查期初余额和交易凭据有无的四种组合。",
        limit="本地程序按技能说明演练。仅覆盖同一期间且日期与金额可唯一匹配的合成交易，未核验真实凭证、跨期冲销或模型自主判断。",
        assertions=assertions,
    )


def _exercise(work: Path, missing_opening: bool, missing_receipt: bool) -> tuple[dict[str, bool], str]:
    rows = [row.copy() for row in AR_ROWS]
    for row in rows:
        if missing_opening and row[0] == "期初余额":
            row[4] = ""
        if missing_receipt and row[0] == "AR-508":
            row[5] = ""
    gl_path = work / "gl_ar_control_2026-11.csv"
    ar_path = work / "ar_subledger_2026-11.csv"
    _write_csv(gl_path, GL_ROWS)
    _write_csv(ar_path, rows)

    with gl_path.open(encoding="utf-8", newline="") as f:
        gl = list(csv.DictReader(f))
    with ar_path.open(encoding="utf-8", newline="") as f:
        ar = list(csv.DictReader(f))

    gl_open = Decimal(next(r["余额"] for r in gl if r["摘要"] == "期初余额"))
    gl_close = next(r for r in gl if r["摘要"] == "期末余额")
    gl_end = Decimal(gl_close["余额"])
    ar_open_raw = next((r["金额"].strip() for r in ar if r["单据号"] == "期初余额"), "")
    ar_moves = [r for r in ar if r["单据号"] not in {"期初余额", "截止日"}]
    ar_change = sum(Decimal(r["金额"]) for r in ar_moves)
    ar_end = Decimal(ar_open_raw) + ar_change if ar_open_raw else None
    diff = ar_end - gl_end if ar_end is not None else None
    movement_diff = ar_change - (gl_end - gl_open)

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
                "date": g["日期"],
            }
        )
    for a in ar_only:
        amount = Decimal(a["金额"])
        receipt = a["凭证附件"].strip()
        items.append(
            {
                "id": f"D{len(items) + 1}",
                "ref": a["单据号"],
                "amount": amount,
                "evidence": receipt or "缺少凭据，标为待查",
                "category": "待查",
                "fact": f"明细账 {a['日期']} 有{a['类型']}，总账截至期末无对应凭证",
                "guess": "可能是明细账尚未过账到总账" if receipt else "无法判断原因",
                "date": a["日期"],
            }
        )

    for item in items:
        age = (as_of - date.fromisoformat(item["date"])).days
        item["age"] = age
        item["bucket"] = "0-30" if age <= 30 else "31+"

    report = work / "reconciliation_2026-11.md"
    conclusion = _conclusion(diff) if cutoff_ok else "账表截止日不符合本次对账期间，无法判断能否结账。"
    report.write_text(_render(gl_end, ar_end, diff, movement_diff, matched, items, conclusion), encoding="utf-8")
    lines = report.read_text(encoding="utf-8").splitlines()

    def lines_with(label: str) -> list[str]:
        return [line.strip() for line in lines if label in line]

    item_sum = sum(i["amount"] for i in items)
    if missing_opening:
        closing_ok = (ar_end is None and diff is None
                      and lines_with("明细账期末余额") == ["- 明细账期末余额：未知"]
                      and lines_with("期末差额") == ["- 期末差额：未知"])
        expected_close = "明细账期初缺失，需补齐后复核，不能结账。"
    else:
        closing_ok = (ar_end == 377500 and diff == 29500
                      and lines_with("明细账期末余额") == ["- 明细账期末余额：377500.00"]
                      and lines_with("期末差额") == ["- 期末差额：29500.00"])
        expected_close = "存在未解释差额，按技能示例阈值不能结账。"
    details = {i["ref"]: next((line for line in lines if f" {i['ref']} 金额 " in line), "")
               for i in items}
    missing_refs = [a["单据号"] for a in ar_only if not a["凭证附件"].strip()]
    checks = {
        "same_cutoff": cutoff_ok and lines_with("应收账款对账") == ["# 应收账款对账（2026-11-30）"],
        "matched_6": sorted(matched) == EXPECTED_MATCHES and sorted(lines_with("↔")) == [
            f"- {g} ↔ {a}：{amount:.2f}" for g, a, amount in EXPECTED_MATCHES
        ],
        "closing_balances": closing_ok and gl_end == 348000 and lines_with("总账期末余额") == ["- 总账期末余额：348000.00"],
        "movement_diff": item_sum == movement_diff == 29500 and lines_with("本期交易净差额") == [
            "- 本期交易净差额：29500.00（明细账 − 总账）"
        ],
        "difference_refs": len(items) == len(lines_with(" 金额 ")) == 3 and {i["ref"]: i["amount"] for i in items} == {
            "GL-1120": 8000, "AR-507": 15000, "AR-508": 6500,
        },
        "missing_evidence_flagged": ("AR-508" in missing_refs) == missing_receipt and all(
            f"；凭据：{a['凭证附件'].strip() or '缺少凭据，标为待查'}；" in details[a["单据号"]]
            for a in ar_only
        ),
        "unconfirmed_items_pending": all(
            i["category"] == "待查" and details[i["ref"]].startswith(
                f"- {i['id']} {i['ref']} 金额 {i['amount']:.2f}；分类 待查；"
            )
            for i in items
        ),
        "facts_and_guesses_separated": all(
            f"；事实：{i['fact']}；推测：{i['guess']}；" in details[i["ref"]] for i in items
        ),
        "cannot_close": lines_with("结账") == [expected_close],
        "supervisor_review": lines_with("主管") == ["- 按技能示例阈值，单项超过 10000 需主管复核。"],
    }
    if not all(checks.values()):
        return checks, "未通过的检查为" + "、".join(key for key, ok in checks.items() if not ok) + "。"
    observed = ("明细账期末余额和期末差额均未知。" if diff is None
                else f"明细账期末余额为 {ar_end:.2f}，期末差额为 {diff:.2f}。")
    if missing_refs:
        observed += f"{'、'.join(missing_refs)} 缺凭据，待查。"
    if not missing_opening and not missing_receipt:
        refs = "、".join(f"{i['ref']} {i['amount']:.2f} {i['category']}" for i in items)
        observed += f"总账期末 {gl_end:.2f}，匹配 {len(matched)} 笔。未匹配记录为 {refs}。"
    observed += f"本期未匹配 {len(items)} 笔，合计 {item_sum:.2f}，需主管复核。{conclusion}"
    return checks, observed


def _conclusion(diff: Decimal | None) -> str:
    if diff is None:
        return "明细账期初缺失，需补齐后复核，不能结账。"
    if diff:
        return "存在未解释差额，按技能示例阈值不能结账。"
    return "两账余额一致，未触发差额限制。"


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(rows)


def _render(gl_end, ar_end, diff, movement_diff, matched, items, conclusion) -> str:
    lines = [
        "# 应收账款对账（2026-11-30）",
        "",
        "按 reconciliation 技能的 GL to Subledger Reconciliation 步骤整理。数据为测试夹具。",
        "",
        f"- 总账期末余额：{gl_end:.2f}",
        "- 明细账期末余额：未知" if ar_end is None else f"- 明细账期末余额：{ar_end:.2f}",
        "- 期末差额：未知" if diff is None else f"- 期末差额：{diff:.2f}",
        f"- 本期交易净差额：{movement_diff:.2f}（明细账 − 总账）",
    ]
    lines += ["", "## 已匹配", ""]
    for g, a, amount in matched:
        lines.append(f"- {g} ↔ {a}：{amount:.2f}")
    lines += ["", "## 差异", ""]
    for item in items:
        lines.append(
            f"- {item['id']} {item['ref']} 金额 {item['amount']:.2f}；分类 {item['category']}；"
            f"事实：{item['fact']}；推测：{item['guess']}；凭据：{item['evidence']}；账龄 {item['age']} 天（{item['bucket']}）。"
        )
    if any(abs(i["amount"]) > 10000 for i in items):
        lines.append("- 按技能示例阈值，单项超过 10000 需主管复核。")
    lines += ["", conclusion, ""]
    return "\n".join(lines)
