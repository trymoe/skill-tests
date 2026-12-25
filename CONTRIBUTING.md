# 贡献指南

## 新增一个测试

1. 确认技能符合 [docs/SPEC.md](docs/SPEC.md) 的收录范围。
2. 复制 `templates/skill-test/` 为 `tests/<skill-id>/`。
3. 填写 `skill.json`：`id`、上游 `repo`、40 位 `commit`、`skillPath`、`kind`、环境配置、入口脚本和关键计分项 `requiredChecks`。如有次要交付要求，提前列入 `secondaryChecks`。
4. 在 `run.py` 中实现 `run(ctx)`：
   - 用脚本生成合成输入；
   - 从 `ctx.skill_checkout` 读取运行时拉取的上游文件；
   - 运行必要脚本并做断言；
   - 返回 `Outcome`，用 `coverage` 概括任务范围，用 `limit` 说明未测内容，写全站内字段。
5. 本地执行：

```bash
./scripts/run.sh fetch <skill-id>
./scripts/run.sh run <skill-id> --offline
```

6. 运行 `./scripts/run.sh validate-results results/*.json` 检查单项与目录汇总。为关键断言添加失败反例，并用 `PYTHONPATH=runner .venv/bin/python -m unittest discover -s regression` 运行回归测试。
7. 不要提交上游源码、密钥、真实业务数据和大体积产物。

## 更新已有测试

- 上游 commit 变更时，先改 `skill.json`，再重跑，并以新结果为准。
- 不要为了贴近旧结论而改断言。
- 若实际结果从 passed 变为 partial 或 failed，直接记录。

## 代码约定

- 测试入口必须是 `run(ctx)`。
- 路径一律通过 `ctx.work`、`ctx.skill_checkout`、`ctx.root` 取得。
- 计分项放入 `assertions`，额外对照放入 `observations`。关键项失败必须记为 `failed`。只有次要项失败时记为 `partial`，并填写失败项的 `detail`。仅作观察的子进程用 `ctx.observe` 记录超时和启动失败。
- 中文结果字段要写清日期以外的环境、输入、操作、预期、实际和限制。
