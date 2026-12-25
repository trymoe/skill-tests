# 结果目录

`python -m skill_tests run` 会在这里写出 `<skill-id>.json` 与 `summary.json`。

汇总覆盖同目录的全部单项结果，按文件名排序。只重跑部分技能时，其余记录和测试日期保持不变，退出码只反映本次执行。用 `./scripts/run.sh validate-results results/*.json` 检查字段、文件名与汇总是否一致。单独保存一次运行时，用 `--out` 指向空目录。

这些 JSON 是某次实际运行的记录，不是站内已发布结果的副本。重跑后应以新文件为准。
工作产物（办公文件、截图）留在 `.work/`，不放在本目录。
