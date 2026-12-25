from __future__ import annotations

import zipfile
from pathlib import Path

from skill_tests.context import Assertion, Context, Outcome

SKILL_MD = """---
name: weekly-feedback-digest
description: 把一周内收集的用户反馈整理成周报。当用户说“整理本周反馈”“出一份反馈周报”或在每周固定时间要求归纳反馈时使用。
---

# 每周反馈整理

## 何时触发

- 用户要求整理某一周的用户反馈。
- 用户给出反馈文件并要求归纳成周报。

## 输入

- 反馈记录，至少包含日期和反馈内容。
- 周报覆盖的日期范围。

## 步骤

1. 读取反馈记录，去掉日期范围之外的条目。
2. 合并重复反馈。
3. 按主题归类。
4. 每个主题统计条数并摘录代表原文。
5. 标出需要跟进的问题。
6. 按 [references/weekly-report-template.md](references/weekly-report-template.md) 输出周报。

## 完成标准

- 周报写明日期范围、反馈总数、去重后数量。
- 输出为 Markdown 文件，不发送给任何人。
"""

TEMPLATE = """# 反馈周报（YYYY-MM-DD ～ YYYY-MM-DD）

- 反馈总数：N 条
- 去重后：M 条

## 主题分布

| 主题 | 条数 | 代表摘录 |
| --- | --- | --- |
| 功能 | | |
| 其他 | | |
"""


def run(ctx: Context) -> Outcome:
    work = ctx.work
    skill_dir = work / "weekly-feedback-digest"
    (skill_dir / "references").mkdir(parents=True)
    files = {
        f"{skill_dir.name}/SKILL.md": SKILL_MD.encode("utf-8"),
        f"{skill_dir.name}/references/weekly-report-template.md": TEMPLATE.encode("utf-8"),
    }
    for name, content in files.items():
        (work / name).write_bytes(content)

    bad = work / "bad-skill"
    bad.mkdir()
    (bad / "SKILL.md").write_text("# no frontmatter\n", encoding="utf-8")

    creator = ctx.skill_checkout
    validate_new = ctx.run([ctx.python(), str(creator / "scripts" / "quick_validate.py"), str(skill_dir)], cwd=creator)
    pptx_skill = creator.parent / "pptx"
    validate_pptx = ctx.run([ctx.python(), str(creator / "scripts" / "quick_validate.py"), str(pptx_skill)], cwd=creator)
    validate_bad = ctx.run([ctx.python(), str(creator / "scripts" / "quick_validate.py"), str(bad)], cwd=creator)

    packaged_dir = work / "packaged"
    packaged_dir.mkdir()
    package = ctx.run(
        [ctx.python(), "-m", "scripts.package_skill", str(skill_dir), str(packaged_dir)],
        cwd=creator,
    )
    package_path = packaged_dir / "weekly-feedback-digest.skill"
    names = []
    contents_ok = False
    if package_path.exists():
        with zipfile.ZipFile(package_path) as zf:
            names = zf.namelist()
            contents_ok = sorted(names) == sorted(files) and all(zf.read(name) == data for name, data in files.items())

    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assertions = [
        Assertion("validate_new", validate_new.returncode == 0 and validate_new.stdout.strip() == "Skill is valid!", validate_new.stdout + validate_new.stderr),
        Assertion("validate_pptx_control", validate_pptx.returncode == 0 and validate_pptx.stdout.strip() == "Skill is valid!", validate_pptx.stdout + validate_pptx.stderr),
        Assertion("validate_bad", validate_bad.returncode == 1 and validate_bad.stdout.strip() == "No YAML frontmatter found", validate_bad.stdout + validate_bad.stderr),
        Assertion("package", package.returncode == 0 and package_path.exists(), (package.stdout + package.stderr)[-300:]),
        Assertion("package_contents", contents_ok, str(names)),
        Assertion("frontmatter", "name: weekly-feedback-digest" in text and "description:" in text),
        Assertion("trigger_and_steps", "何时触发" in text and "步骤" in text and "weekly-report-template.md" in text),
        Assertion("template_exists", (skill_dir / "references" / "weekly-report-template.md").exists()),
    ]
    required_ok = all(a.ok for a in assertions)
    # Full skill-creator loop needs a model runtime; keep partial even if packaging works.
    status = "partial" if required_ok else "failed"
    observed = (
        f"新技能校验退出码 {validate_new.returncode}，输出 {validate_new.stdout.strip()!r}；"
        f"pptx 对照退出码 {validate_pptx.returncode}；无效技能退出码 {validate_bad.returncode}，"
        f"输出 {(validate_bad.stdout + validate_bad.stderr).strip()!r}；"
        f"打包退出码 {package.returncode}，包内文件 {names}，文件名和内容均与输入一致={contents_ok}。"
    )
    return Outcome(
        status=status,
        input="按示例任务生成 weekly-feedback-digest 技能目录：SKILL.md 含触发条件、输入、步骤和完成标准，并附周报模板。",
        method="按上游 skill-creator 的编写与打包说明生成技能；运行 quick_validate.py 校验新技能、上游 pptx 技能和无效目录；运行 package_skill 打包并检查包内文件。",
        expected="新技能通过校验，名称、触发描述、步骤和模板齐全并被打包；无效技能被拒绝。",
        observed=observed,
        limit="只覆盖编写、校验和打包。测试用例运行、with-skill 与基线对比、评分汇总和描述优化依赖模型运行环境，本次未执行，因此最高记为 partial。",
        assertions=assertions,
        environment_extra=["PyYAML"],
    )
