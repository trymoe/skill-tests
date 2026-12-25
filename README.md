简体中文 | [English](README.en.md)

# TryMoe Skills 测试仓库

本仓库为 [萌测 TryMoe Skills 库](https://try.moe/skills) 提供可复现测试。每个技能固定到上游 GitHub 的某个 commit，任何人都可以按同一入口重跑，并得到与站内「测试结果」字段对应的 JSON。

This repository is the reproducible test harness for TryMoe Skills. Upstream skill sources are fetched at a pinned commit at runtime and are not vendored here.

## 目录结构

```
docs/                 测试规范、环境说明
schema/               元数据与结果 JSON Schema
runner/skill_tests/   统一运行入口
environments/         按环境划分的依赖、锁文件、Dockerfile、devcontainer
tests/<skill-id>/     每个技能一份元数据与测试脚本
regression/           运行器与各用例的回归测试
templates/skill-test/ 新增测试模板
results/              最近一次实际跑出的结果 JSON
.github/workflows/    仅手动触发的离线测试工作流
```

## 快速开始

先按[环境说明](docs/ENVIRONMENTS.md)准备 Git、Python 3.12 和办公工具。安装脚本在找不到 Google Chrome 时会下载 Playwright 的 Chromium 无头浏览器。当前七项无需 npm。

```bash
./scripts/bootstrap.sh
./scripts/run.sh fetch
./scripts/run.sh run --offline
```

以下命令分别用于列出技能、按需拉取、重跑单项、检查结果和运行回归测试。

```bash
PYTHONPATH=runner .venv/bin/python -m skill_tests list
PYTHONPATH=runner .venv/bin/python -m skill_tests fetch pptx xlsx
PYTHONPATH=runner .venv/bin/python -m skill_tests run pdf --offline --out results
PYTHONPATH=runner .venv/bin/python -m skill_tests validate-results results/*.json
PYTHONPATH=runner .venv/bin/python -m unittest discover -s regression
```

`fetch` 联网拉取固定提交。每次复用缓存前都会校验提交及工作树，旧版缓存需要重新 `fetch`。`run --offline` 禁止自动拉取，并使用浏览器离线上下文。需要隔离子进程网络时，请按环境说明使用 Docker 的 `--network none`。

重跑单项会更新该项及同目录的 `summary.json`，其余记录保留。要单独保存本批结果，可用 `--out` 指定空目录。

查看[最新对照](results/COMPARISON.md)时，`status` 只评价 `coverage` 所列任务。单项记录的 `meta.assertions` 是计分检查，`meta.observations` 保存额外对照，`value.limit` 说明适用限制。当前七项没有评估模型独立完成任务的能力。

## 设计要点

- 不把上游技能源码或脚本放进本仓库。许可证不明确的第三方内容只在运行时按 commit 拉取。
- 测试输入一律由脚本生成合成数据，不使用真实客户文件。
- 大体积产物（pptx/xlsx/docx/pdf/截图）只写在 `.work/`，不提交。
- 结果 JSON 的 `value` 字段与站内测试结果一致：`kind`、`status`、`testedAt`、`environment`、`input`、`method`、`expected`、`observed`、`limit`。
- 不同技能使用不同环境配置：`python`、`office`（LibreOffice / Poppler / Pandoc）、`browser`（Chrome 或 Chromium + Playwright）。

更细的判定标准见 [docs/SPEC.md](docs/SPEC.md)，环境见 [docs/ENVIRONMENTS.md](docs/ENVIRONMENTS.md)，新增测试见 [CONTRIBUTING.md](CONTRIBUTING.md)。

GitHub Actions 工作流 `skill-tests` 只保留 `workflow_dispatch`，需手动触发，push 和 pull request 不会自动运行。

## 许可证

本仓库代码与文档使用 GPL-3.0-only，版权归 © TryMoe。测试夹具中的 DM Sans、Fraunces 字体子集遵循 SIL Open Font License 1.1。上游技能不纳入本仓库，仍遵循其各自许可证。
