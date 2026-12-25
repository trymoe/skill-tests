# 2026-12-25 精简依赖与修复判分后复测

[七项任务](summary.json)全部通过，94 项计分检查全部通过。与精简前的 `63f9729` 对比，上游版本、计分项和对照结果均一致。站内九个结果字段中只有环境说明发生变化。测试只覆盖下表列明的任务，未测模型独立完成任务的能力。

Ubuntu 在全新虚拟环境中断网安装 21 个锁定包，依赖检查通过。Ubuntu 和 macOS 各通过 32 项回归测试。缺少 `coverage` 的旧记录仍可校验，空检查列表或含失败项的记录无法再以 `passed` 通过校验。

比对精简前后的产物，两份 Excel 工作簿的六张表在公式和计算值两种读取方式下均一致。DOCX、PPTX 和技能包内的文件顺序与内容一致。PDF 明细 CSV、浏览器检查记录与四份对账报告也一致。

| 技能 | 精简前 | 精简后 | 计分检查 | 核对结果 |
| --- | --- | --- | --- | --- |
| [PDF](pdf.json) | 通过 | 通过 | 5/5 | 原始提取有 15 格需要规范化字形，文字层仍可读出遮挡金额。转图复核后，CSV 的 9 行、45 个核心字段全部一致，遮挡金额留空。 |
| [Frontend Slides](frontend-slides.json) | 通过 | 通过 | 6/6 | 两版均通过五页键盘导航、图片和比例检查。交付版断网后实际渲染 DM Sans 和 Fraunces，外链对照版断网回退到 Noto。 |
| [Reconciliation](reconciliation.json) | 通过 | 通过 | 43/43 | 期初余额和交易凭据有无共四种组合。均匹配 6 笔，3 笔未匹配交易合计 29,500。期初缺失时，明细账期末余额和期末差额均标为未知。缺凭据明示待查，四种场景均需主管复核且不能结账。 |
| [Skill Creator](skill-creator.json) | 通过 | 通过 | 9/9 | 预写样例通过校验，无效样例按预期被拒。模板链接和字段齐全，包内两份文件逐字节一致。未测模型创建、实际触发、基线对比或优化。 |
| [DOCX](docx.json) | 通过 | 通过 | 12/12 | 正文替换 4 处，页眉、表格、原稿和分页保持不变，渲染 2 页。 |
| [PPTX](pptx.json) | 通过 | 通过 | 10/10 | 仅第 2 页 XML 改动，保留版式、母版和三页备注。缩略图生成成功，继续单列观察。 |
| [XLSX](xlsx.json) | 通过 | 通过 | 9/9 | 去重后 10 单，8 个公式两次重算均无错误。改动 A001 后合计由 11,545.50 增至 11,645.50。 |

正式结果来自 Ubuntu 24.04.5 LTS（aarch64）、Python 3.12.3、LibreOffice 24.2.7.2、Pandoc 3.1.3 和 Chromium 140.0.7339.16。上游缓存只读，使用 `--network none` 和 `--offline`。PDF 解析器提示缺少字体边界框，表格与 CSV 回读检查均通过。

## 历史记录 · 按任务范围复测（63f9729）

按[评分规则](../docs/SPEC.md)区分计分检查、额外观察与任务范围后，PDF、Frontend Slides、Reconciliation 和 Skill Creator 从部分通过变为通过。上游版本未变化。Ubuntu 容器与 macOS 各通过 31 项回归测试。该轮还单独联网运行了 Frontend Slides，外链版联网时实际渲染 DMSans9pt-Regular 和 Fraunces-9ptBlack，断网时回退。

## 历史记录 · 上轮修复后复测（5064b90）

下表为上轮在相同 Ubuntu 环境下的结果，单项链接指向本目录最新记录。

| 技能 | 旧记录 | 复测 | 核对结果 |
| --- | --- | --- | --- |
| [docx](docx.json) | passed | passed | 正文替换 4 处，页眉、表格 XML、原稿和分页保持不变，渲染 2 页。 |
| [pptx](pptx.json) | passed | passed | 对比整个压缩包，仅第 2 页 XML 改动，实际使用的版式、母版和三页备注均保留。 |
| [xlsx](xlsx.json) | passed | passed | 去重后 10 单，8 个公式两次重算均无错误。改动 A001 后合计由 11545.50 增至 11645.50。 |
| [pdf](pdf.json) | partial | partial | 3 页表头及 9 行明细逐格核对一致，12 月 8 日的金额留空。原始提取需要规范化字形，文字层仍可读出遮挡金额。 |
| [frontend-slides](frontend-slides.json) | partial | partial | 键盘翻页和本地图片正常。默认版断网回退到 Noto 字体，嵌入版实际渲染 DMSans-Regular 和 Fraunces-Black。 |
| [reconciliation](reconciliation.json) | passed | partial | 两表截止日一致，6 笔匹配，3 笔差异合计 29500。明细账期初 300000 依赖假定，差异原因含推测，按当时的评分规则降级。 |
| [skill-creator](skill-creator.json) | partial | partial | 无效样本按预期原因被拒，包内两份文件逐字节一致。没有运行模型评估与迭代。 |

本次合计 3 项通过、4 项部分通过、0 项失败。单独从空缓存启动 Office 与 Browser 镜像，分别运行 4 项和 1 项，与全量结果一致。

另在 macOS arm64 上使用 LibreOfficeDev 26.8.0.0.alpha0 复测。Excel 首轮重算在 89 秒后超时，报告保留了脚本退出码和超时原因。其他六项与上表状态相同。该次运行共 2 项通过、4 项部分通过、1 项失败，未混入 Ubuntu 汇总。

## 历史记录 · 首次统一运行与 proposed_results 的对照

以下保留首次统一运行的历史对照。首次运行的状态与 2026-12-25 手工稿一致，环境、输入生成方式和部分观察细节不同。

| 技能 | 手工稿 | 首次统一运行 | 主要差异 |
| --- | --- | --- | --- |
| pptx | passed | passed | 环境改为 Ubuntu 24.04 / Python 3.12 / LibreOffice 24.2。输入改由 python-pptx 生成，不再使用 pptxgenjs。结论相同。 |
| xlsx | passed | passed | 汇总数字与改 A001 后的重算结果相同。本次没有复现手工稿里第一次公式写错的过程。pandas 锁定为 2.2.3。 |
| docx | passed | passed | 输入改由 python-docx 生成。merge_runs 前后连续“星河项目”仍是 3→4，页眉保留，渲染 2 页。 |
| pdf | partial | partial | 仍因 pdfplumber 抽出异常汉字、并读出涂污格文字层而记 partial。测试 PDF 改为 HTML 经 Chromium 打印，不再使用手工稿中的 Chrome 157 / Debian 13。convert_pdf_to_images.py 在已安装 pdf2image 的环境中一次成功。 |
| frontend-slides | partial | partial | 离线时模板默认 Google Fonts 版本实际字形回退到 Noto Sans CJK SC；嵌入字体版本仍用 DM Sans。本次 CI/离线跑法默认只测 offline，不测联网加载 Google Fonts。extract-pptx.py 仅确认退出码 0。 |
| skill-creator | partial | partial | 校验、对照和打包通过；模型评估闭环仍未跑。 |
| reconciliation | passed | passed | 差额 29500、3 笔差异、缺凭据标待查、不能结账，与手工稿一致。本次把步骤写成可重复脚本，限制里写明这是指令演练。 |

手工稿中的 Debian 13、Python 3.13.5、LibreOffice 26.8、本机路径 `/workspace/skill-tests/...` 不再作为本次结果。
