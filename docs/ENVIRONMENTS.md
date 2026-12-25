# 环境要求

不同技能需要的工具不同。本仓库按配置隔离，而不是假设一台机器什么都有。

## 配置

| 配置 | 用途 | 主要依赖 |
| --- | --- | --- |
| `python` | 纯脚本、指令演练 | Python 3.12+、PyYAML |
| `office` | pptx / xlsx / docx / pdf | 上一行，外加 LibreOffice、Poppler、Pandoc、中文字体、openpyxl、python-pptx、python-docx、pdfplumber、pdf2image，PDF 生成还需要 Playwright 和 Chromium |
| `browser` | HTML 演示与浏览器检查 | Python、Playwright、Chrome 或 Chromium、fontconfig |
| `all` | 本机或手动触发的工作流一次跑完全部 7 项 | 以上全部 |

对应文件：

- `environments/python/requirements.lock`
- `environments/browser/Dockerfile`
- `environments/all/Dockerfile`（共用构建步骤，`office` 和 `all` 两个目标）
- `.devcontainer/devcontainer.json`

## 本机准备

```bash
./scripts/bootstrap.sh
```

脚本会创建 `.venv`，按锁文件安装 Python 依赖，并在系统没有 `google-chrome` 时安装 Chromium 无头浏览器。七个用例均使用 Python 准备输入。Debian / Ubuntu 上可先安装以下系统包，再运行上面的脚本。

```bash
sudo apt-get install -y git python3-venv libreoffice-impress libreoffice-writer libreoffice-calc \
  poppler-utils pandoc zip unzip fonts-noto-cjk fontconfig
```

若 Linux 缺少浏览器系统库，在完成安装脚本后运行 `.venv/bin/python -m playwright install-deps chromium`。浏览器测试优先使用 PATH 中的 `google-chrome`，实际版本记录在 `meta.versions.chromium`。

## 容器

从仓库根目录构建。默认启动命令先获取当前配置需要的固定提交，再运行离线测试。某一项获取失败，仍会尝试其余各项并输出失败记录。默认构建 `all` 目标，运行全部七项。只跑办公或浏览器用例时，可选用下面对应的构建命令。

```bash
docker build -f environments/all/Dockerfile -t trymoe-skill-tests .
# docker build -f environments/all/Dockerfile --target office -t trymoe-skill-tests .
# docker build -f environments/browser/Dockerfile -t trymoe-skill-tests .
mkdir -p results/work
docker run --rm -v "$PWD/results/work:/opt/skill-tests/results" trymoe-skill-tests
```

需要强制断网时，将获取缓存和测试拆成两次运行。为不同批次选择独立的结果目录。

```bash
mkdir -p .cache results/ci
docker run --rm -v "$PWD/.cache:/opt/skill-tests/.cache" trymoe-skill-tests python -m skill_tests fetch
docker run --rm --network none -v "$PWD/.cache:/opt/skill-tests/.cache:ro" \
  -v "$PWD/results/ci:/opt/skill-tests/results" trymoe-skill-tests python -m skill_tests run --offline
```

## 隔离原则

- Python 依赖装在仓库内 `.venv`，不改系统 site-packages。
- 上游技能检出到 `.cache/upstream/`，保留浅克隆的 Git 元数据。旧缓存、提交不匹配、工作树有改动或额外文件时，离线模式会拒绝执行。重新 `fetch` 会用验证过的新检出替换对应缓存。
- 每次测试使用独立 `.work/<skill-id>/`。
- 浏览器离线检查使用 Playwright 的 offline context，并用单独的 fontconfig 屏蔽本机同名字体，避免把系统字体误判成网页字体。
- 手动触发的工作流先联网安装依赖并 `fetch`，再以 `--offline` 跑测试。测试阶段不配置任何 secret。该工作流不会因 push 或 pull request 自动运行。

## 版本记录

`python -m skill_tests run` 每批探测一次工具和依赖版本，各用例独立补充其实际启动的浏览器版本，写入结果 JSON 的 `environment` 和 `meta.versions`。锁文件记录 Python 包版本；系统包版本以运行时探测为准，因为发行版会更新 LibreOffice 与 Poppler。
