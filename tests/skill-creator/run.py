from __future__ import annotations

import posixpath
import re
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


def _markdown(path: Path) -> str:
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    # Comments and code examples cannot supply the fixture's instructions or links.
    return re.sub(r"<!--.*?(?:-->|\Z)|(```|~~~).*?(?:\1|\Z)|`[^`\n]*`", "", text, flags=re.S)


def run(ctx: Context) -> Outcome:
    work = ctx.work
    skill_dir = work / "weekly-feedback-digest"
    template_path = "references/weekly-report-template.md"
    template_file = skill_dir / template_path
    template_file.parent.mkdir(parents=True)
    files = {
        f"{skill_dir.name}/SKILL.md": SKILL_MD.encode("utf-8"),
        f"{skill_dir.name}/{template_path}": TEMPLATE.encode("utf-8"),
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

    header, _, body = _markdown(skill_dir / "SKILL.md").partition("\n---\n")
    description = next((line for line in header.splitlines() if line.startswith("description:")), "")
    parts = re.split(r"(?m)^##[ \t]+(.+?)[ \t]*$", body)
    sections = dict(zip(parts[1::2], parts[2::2]))
    required = {"何时触发": "反馈", "输入": "反馈", "步骤": "合并重复反馈", "完成标准": "周报"}
    links = re.findall(r"(?<![!\\])\[[^]\n]+\]\(([^()\s]+)\)", sections.get("步骤", ""))
    template = _markdown(template_file)
    counts = set(re.findall(r"(?m)^[ \t]*(?:[-*+] +)?(反馈总数|去重后) *[：:] *\S", template))
    columns = [{cell.strip() for cell in row.split("|")} for row in template.splitlines() if "|" in row]
    assertions = [
        Assertion("validate_new", validate_new.returncode == 0 and validate_new.stdout.strip() == "Skill is valid!", validate_new.stdout + validate_new.stderr),
        Assertion("validate_pptx_control", validate_pptx.returncode == 0 and validate_pptx.stdout.strip() == "Skill is valid!", validate_pptx.stdout + validate_pptx.stderr),
        Assertion("validate_bad", validate_bad.returncode == 1 and validate_bad.stdout.strip() == "No YAML frontmatter found", validate_bad.stdout + validate_bad.stderr),
        Assertion("package", package.returncode == 0 and package_path.exists(), (package.stdout + package.stderr)[-300:]),
        Assertion("package_contents", contents_ok, str(names)),
        Assertion("frontmatter", f"name: {skill_dir.name}" in header.splitlines() and "整理本周反馈" in description),
        Assertion("trigger_and_steps", all(keyword in sections.get(title, "") for title, keyword in required.items())),
        Assertion("template_link", template_file.is_file() and any(posixpath.normpath(link) == template_path for link in links)),
        Assertion("template_fields", len(counts) == 2 and any({"主题", "条数", "代表摘录"} <= row for row in columns)),
    ]
    failed = [a.name for a in assertions if not a.ok]
    observed = (
        f"预写样例校验退出码 {validate_new.returncode}，输出 {validate_new.stdout.strip()!r}。"
        f"pptx 对照退出码 {validate_pptx.returncode}。无效样例退出码 {validate_bad.returncode}，"
        f"输出 {(validate_bad.stdout + validate_bad.stderr).strip()!r}。"
        f"打包退出码 {package.returncode}，包内文件 {names}，路径和内容与输入{'一致' if contents_ok else '不一致'}。"
    )
    if failed:
        observed += "未通过的检查为 " + "、".join(failed) + "。"
    return Outcome(
        status="failed" if failed else "passed",
        coverage="离线校验预写技能与无效样例，核对模板引用和归档完整性。",
        input="预写的 weekly-feedback-digest 技能和周报模板、上游 pptx 技能，以及缺少 YAML 文件头的无效样例。",
        method="用上游 quick_validate.py 校验三个目录。排除 Markdown 注释和代码示例，核对四个章节的正文、步骤中相对链接的目标和周报模板字段。用上游 package_skill 打包，逐文件比对路径和内容。",
        expected="周报和 pptx 样例通过校验，缺少文件头的样例被拒绝。周报样例的名称、触发条件、步骤与模板齐全，包内文件与输入逐字节一致。",
        observed=observed,
        limit="样例由测试代码预写。未评估模型从需求创建技能、实际触发与生成周报、启用技能与基线的对比、评分迭代或描述优化。",
        assertions=assertions,
    )
