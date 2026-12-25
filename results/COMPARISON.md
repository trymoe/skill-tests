# 2026-12-25 加强交付物检查后复测

[七项任务](summary.json)全部通过。与 `b9af3c0` 相比，固定的上游提交及 94 项计分检查名称均未变化。本轮逐项核对交付物内容，并在每份 `skill.json` 中明确计分清单。以下成绩只适用于指定的合成样例，未测模型独立完成任务的能力。

| 技能 | 计分检查 | 本轮核对结果 |
| --- | --- | --- |
| [Reconciliation](reconciliation.json) | 43/43 | 四种资料组合均匹配 6 笔，逐笔金额正确。3 笔待查共 29,500，均要求主管复核且不能结账。缺期初时明细账期末余额和期末差额都标为未知。 |
| [XLSX](xlsx.json) | 9/9 | 去重后 10 单、重复 3 单，逐行核对含来源。10 至 12 月各增加一笔已有订单的金额，分别增加 100、200 和 300。8 个公式重算后合计由 11,545.50 变为 12,145.50。 |
| [Frontend Slides](frontend-slides.json) | 6/6 | 两版实际可见页均依次为 1、2、3、4、5、5、4，首页图片正常显示。嵌入版断网仍使用 DM Sans 和 Fraunces，外链对照版回退到 Noto。本轮未测联网加载。 |
| [PDF](pdf.json) | 5/5 | CSV 表头和 9 行共 54 个明细字段均一致，遮挡金额留空，备注中没有该数值。原始提取仍有 15 格字形需要规范化，文字层可读出被遮挡金额。 |
| [PPTX](pptx.json) | 10/10 | 仅第 2 页标题变化，表格、版式、母版和备注保留。再次编辑并保存后，回读标题为“本季度总结（再编辑）”。 |
| [DOCX](docx.json) | 12/12 | 正文 4 处替换正确，副本和另存件逐段一致，页眉、表格和分页保留，渲染为 2 页。 |
| [Skill Creator](skill-creator.json) | 9/9 | 校验预写样例及无效对照，核对四节正文、模板相对链接和字段，归档中的两个文件与输入逐字节一致。 |

Ubuntu 和 macOS 各通过 59 项回归测试，较上轮增加 27 项。另在临时目录中为每个技能构造 10 份无效记录，70 份均被拒绝。模拟 DOCX 预览、PPTX 缩略图和演示文稿辅助提取超时，主任务依然通过。模拟必需的 PPTX 文本提取超时，任务按预期失败。

正式结果来自 Ubuntu 24.04.5 LTS（aarch64）、Python 3.12.3、LibreOffice 24.2.7.2、Pandoc 3.1.3 和 Chromium 140.0.7339.16。21 个 Python 包与锁文件一致。上游缓存只读，使用 `--network none` 和 `--offline`。PDF 解析器提示缺少字体边界框，表格和 CSV 校验均通过。单独构建的 `office` 目标也通过全部四个办公用例。

## 历史记录 · 精简依赖与修复旧记录判分（b9af3c0）

七个技能和 94 项计分检查全部通过。与 `0273d6c` 比较，站内九个结果字段中只有环境说明变化。Ubuntu 和 macOS 各通过 32 项回归测试。当时 Excel 只改动 10 月的 A001，合计由 11,545.50 增至 11,645.50。

## 历史记录 · 按任务范围复测（0273d6c）

按[评分规则](../docs/SPEC.md)区分计分检查、额外观察与任务范围后，PDF、Frontend Slides、Reconciliation 和 Skill Creator 从部分通过变为通过。上游版本未变化。Ubuntu 容器与 macOS 各通过 31 项回归测试。该轮还单独联网运行了 Frontend Slides，外链版联网时实际渲染 DMSans9pt-Regular 和 Fraunces-9ptBlack，断网时回退。

## 历史记录 · 上轮修复后复测（71a4fce）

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
