from skill_tests.context import Assertion, Context, Outcome


def run(ctx: Context) -> Outcome:
    skill_text = ctx.skill_md.read_text(encoding="utf-8")
    sample = ctx.work / "input.txt"
    sample.write_text("synthetic fixture\n", encoding="utf-8")
    ok = "name:" in skill_text and sample.exists()
    return Outcome(
        status="passed" if ok else "failed",
        coverage="技能文件和合成输入的可读性检查",
        input="脚本生成的合成文本 input.txt。",
        method="读取固定 commit 的 SKILL.md，并检查合成输入已生成。",
        expected="技能文件可读，合成输入存在。",
        observed=f"SKILL.md 长度 {len(skill_text)}，input.txt 存在={sample.exists()}。",
        limit="这是模板，不能直接作为真实技能结论。",
        assertions=[Assertion("template_smoke", ok)],
    )
