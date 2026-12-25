# 结果目录

`python -m skill_tests run` 会在这里写出 `<skill-id>.json` 与 `summary.json`。

汇总覆盖同目录的全部单项结果，按文件名排序。只重跑部分技能时，其余记录和测试日期保持不变，退出码只反映本次执行。用 `./scripts/run.sh validate-results results/*.json` 检查日期、来源、计分清单、状态、文件名与汇总是否一致。单独保存一次运行时，用 `--out` 指向空目录。

这些 JSON 来自本地实测。重跑会更新本地记录，线上发布另行进行。查看 [COMPARISON.md](COMPARISON.md) 可对照历史评级和测试条件。

汇总的 `coverage` 表示本次任务范围。单项 JSON 中的 `meta.assertions` 参与判分，`meta.observations` 记录原始提取或外链字体等对照，`value.limit` 说明限制。
工作产物（办公文件、截图）留在 `.work/`，不放在本目录。
