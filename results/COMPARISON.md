# 与 proposed_results 的对照

本次结论以重写后的统一入口实际跑出的结果为准。状态与 2026-12-25 手工稿一致，但环境、输入生成方式和部分观察细节不同。

| 技能 | 手工稿 | 本次 | 主要差异 |
| --- | --- | --- | --- |
| pptx | passed | passed | 环境改为 Ubuntu 24.04 / Python 3.12 / LibreOffice 24.2。输入改由 python-pptx 生成，不再使用 pptxgenjs。结论相同。 |
| xlsx | passed | passed | 汇总数字与改 A001 后的重算结果相同。本次没有复现手工稿里第一次公式写错的过程。pandas 锁定为 2.2.3。 |
| docx | passed | passed | 输入改由 python-docx 生成。merge_runs 前后连续“星河项目”仍是 3→4，页眉保留，渲染 2 页。 |
| pdf | partial | partial | 仍因 pdfplumber 抽出异常汉字、并读出涂污格文字层而记 partial。测试 PDF 改为 HTML 经 Chromium 打印，不再使用手工稿中的 Chrome 157 / Debian 13。convert_pdf_to_images.py 在已安装 pdf2image 的环境中一次成功。 |
| frontend-slides | partial | partial | 离线时模板默认 Google Fonts 版本实际字形回退到 Noto Sans CJK SC；嵌入字体版本仍用 DM Sans。本次 CI/离线跑法默认只测 offline，不测联网加载 Google Fonts。extract-pptx.py 仅确认退出码 0。 |
| skill-creator | partial | partial | 校验、对照和打包通过；模型评估闭环仍未跑。 |
| reconciliation | passed | passed | 差额 29500、3 笔差异、缺凭据标待查、不能结账，与手工稿一致。本次把步骤写成可重复脚本，限制里写明这是指令演练。 |

手工稿中的 Debian 13、Python 3.13.5、LibreOffice 26.8、本机路径 `/workspace/skill-tests/...` 不再作为本次结果。
