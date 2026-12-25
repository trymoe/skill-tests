# 环境要求

不同技能需要的工具不同。本仓库按配置隔离，而不是假设一台机器什么都有。

## 配置

| 配置 | 用途 | 主要依赖 |
| --- | --- | --- |
| `python` | 纯脚本、指令演练 | Python 3.12+、PyYAML |
| `office` | pptx / xlsx / docx / pdf | 上一行，外加 LibreOffice、Poppler、Pandoc、中文字体、openpyxl、python-pptx、python-docx、pdfplumber、reportlab |
| `browser` | HTML 演示与浏览器检查 | Python、Playwright、Chrome 或 Chromium、fontconfig |
| `all` | 本机或手动触发的工作流一次跑完全部 7 项 | 以上全部 |

对应文件：

- `environments/python/requirements.lock`
- `environments/node/package-lock.json`（如后续测试需要 Node 生成夹具）
- `environments/office/Dockerfile`
- `environments/browser/Dockerfile`
- `environments/all/Dockerfile`
- `.devcontainer/devcontainer.json`

## 本机准备

```bash
./scripts/bootstrap.sh
```

脚本会创建 `.venv`，按锁文件安装 Python 依赖，并提示系统包。Debian / Ubuntu 上需要：

```bash
sudo apt-get install -y python3-venv libreoffice-impress libreoffice-writer libreoffice-calc \
  poppler-utils pandoc zip unzip fonts-noto-cjk fontconfig
```

浏览器测试优先使用系统里的 `google-chrome`；没有时再使用 Playwright 安装的 Chromium。

## 隔离原则

- Python 依赖装在仓库内 `.venv`，不改系统 site-packages。
- 上游技能检出到 `.cache/upstream/`，与测试代码分开。
- 每次测试使用独立 `.work/<skill-id>/`。
- 浏览器离线检查使用 Playwright 的 offline context，并用单独的 fontconfig 屏蔽本机同名字体，避免把系统字体误判成网页字体。
- 手动触发的工作流先联网安装依赖并 `fetch`，再以 `--offline` 跑测试。测试阶段不配置任何 secret。该工作流不会因 push 或 pull request 自动运行。

## 版本记录

`python -m skill_tests run` 会把实际探测到的版本写入结果 JSON 的 `environment` 和 `meta.versions`。锁文件记录 Python 包版本；系统包版本以运行时探测为准，因为发行版会更新 LibreOffice 与 Poppler。
