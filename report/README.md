# report/ 报告草稿与终稿

## 文件

| 文件 | 内容 |
|---|---|
| `final_report.md` | **终稿（按课程模板六节合并，2026-12-26）**：一、背景与选题；二、方法与系统结构；三、实验设置；四、结果与分析；五、结论；六、AI 使用说明。由 `draft_a.md` 与 `section3_6_draft.md` 合并整理，统一图号（图 2-1、图 4-1～4-3）与表号（表 2-1～2-2、表 3-1～3-4、表 4-1～4-5） |
| `final_report.pdf` | **终稿成品 PDF（29 页，2026-12-28 由组员用 WPS 导出）**：与 `final_report.md` 正文一致，用于课程附件提交 |
| `final_report.docx` | 上述 PDF 对应的 Word 源文件（四张图与公式均为 Word 原生对象） |
| `draft_a.md` | 角色 A 原草稿（第 1、2、4、5 节；保留备查） |
| `section3_6_draft.md` | 角色 B 原草稿（第 3、6 节；A 按统一测量机数据回填 v2，保留备查） |
| `submission_box.md` | 学习通答题框填写稿：队员信息 + 仓库信息 + 终稿正文 Markdown，可直接复制 |
| `appendix_repro.md` | **附录 A（角色 B）**：复现、校验与 CI 手册——一条命令 `run_all.py`、分步命令与耗时、`verify_results.py` 检查项、7 个脚本单测、CI 模板 `scripts/ci-workflow.yml`、跨平台复现摘要、排错表、评分项对照 |
| `appendix_data.md` | **附录 B（角色 B，脚本生成）**：由 `scripts/export_tables.py` 从 `raw.csv`/`summary.csv` 生成的完整 55 行测量明细与加速比表，不手改 |

## 章节归属（终稿）

| 终稿章节 | 原稿来源 | 主笔 |
|---|---|---|
| 一、背景与选题 | 原 §1 | 角色 A |
| 二、方法与系统结构 | 原 §2（+ 新增图 2-1 系统结构/数据流图） | 角色 A |
| 三、实验设置 | 原 §3（+ 数据来源许可、单测覆盖） | 角色 B 初稿，A 按正式数据回填并补并 |
| 四、结果与分析 | 原 §4 + 原 §5（统一编号 4.1–4.8，图 4-1～4-3） | 角色 A（图与图注基于 B 的 `plot_results.py`） |
| 五、结论 | 原 §6（5.1 主要结论、5.2 进阶版完成情况、5.3 不足与下一步、5.4 可复现命令） | 角色 B 初稿，A 合并去重 |
| 六、AI 使用说明 | 新写（6.1 环节与用途、6.2 验证方式、6.3 责任说明） | 组员整理，组长已确认（2026-12-27） |
| 复核与摘要（非正文章节） | 组长 `review_b.md`（2026-12-26 复核，修正 6 处文字 + 1 条舍入注）与 `abstract_b.md`（摘要初稿，供按模板选用）；组员据此回填终稿 |

## 报告模板「仓库信息」填写值（与根目录 README 一致）

- 上游原始仓库（fork 来源）：`https://github.com/jamtrott/spmvbench`
- 核心仓库（代码 + commit 历史）：`https://github.com/xu757/spmvbench`
- 资料仓库（文档 / 资料 / 日志）：`https://github.com/xu757/spmvbench-docs`
- 向上游 PR：无

## 数据规则

- 报告中的每个数字必须能追溯到 `../results/raw.csv` 的某一行；
- 图表必须由 `scripts/plot_results.py` 从 `raw.csv` 生成，不接受手改；
- 所有加速比、带宽、Roofline 天花板以实测为准，不引用冒烟数据。

状态：🔶 终稿 `final_report.md` 已按课程模板六节合并（2026-12-26，含图 2-1 系统结构图与全部数据表/图/分析）。已完成：成员姓名与学号已填（组长 李娴灵 2024141530093、组员 邓雅榕 2024141530099）、卷首按课程要求只写题目名称（无题目编号）；终稿已吸收组长复核的 4 处文字修正（M3 BCSR 达成率 0.603、L3@1 范围限定 M2–M5、§5.1 的 L2 对比表述、§2.2 的 L2 向量加载描述）；组长的 `review_b.md`、`abstract_b.md` 已并入本目录。

**排版导出**：终稿按《计算机组成与体系结构》课程 Word 模板排版（A4、上下左右 2.5 cm、标题黑体 20 pt、章标题黑体 16 pt、正文宋体/Times 12 pt、表格 9–9.5 pt，四张图与公式均为 Word 原生对象）。2026-12-28 由组员更新并由 WPS 导出 `final_report.pdf`（29 页），与 `final_report.docx` 一并入库本目录；此前 2026-12-26 的 28 页版不再使用。

**附录（2026-12-27 新增）**：`appendix_repro.md`（附录 A）与 `appendix_data.md`（附录 B）作为答辩/复现补充材料入库，**不改动已导出的 29 页 PDF 正文**；如需并入正式 PDF，由组员按 Word 模板追加后重新导出。数据表可用 `python scripts/export_tables.py --raw ../results/raw.csv --out ../spmvbench-docs/report/appendix_data.md` 重新生成。

**待办**：① ~~组长确认 §6.1 中本人 AI 使用情况~~（已完成，2026-12-27）；② 将 `report/final_report.pdf` 作为学习通附件提交，答题框粘贴 `submission_box.md`（已填队员信息与仓库信息）。
