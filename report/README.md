# report/ 报告草稿与终稿

## 章节归属

| 章节 | 主笔 | 状态 |
|---|---|---|
| 1 背景与选题（SpMV/CSR 的负载场景、为何选它） | 角色 A | ✅ 初稿 v0.1（`draft_a.md`） |
| 2 体系结构分析与优化设计（Roofline 预期、L0–L4 分层） | 角色 A | ✅ 初稿 v0.1（`draft_a.md`） |
| 3 测试矩阵与评测方法 | 角色 B | ✅ 初稿 `section3_6_draft.md`（A 按统一测量机数据回填 v2） |
| 4 结果与数据分析（加速比、扩展性、格式对比） | 角色 A（B 供图与图注） | ✅ v0.4 已按正式数据回填（`draft_a.md`） |
| 5 优化归因与失效分析（预期现象 → 实测 → 原因） | 角色 A | ✅ v0.4 已按正式数据改写（`draft_a.md`） |
| 6 总结与可复现说明 | 角色 B | ✅ 初稿 `section3_6_draft.md`（A 按统一测量机数据回填 v2） |
| 数字复核（对照 `raw.csv`/`summary.csv` 逐项复算、图文口径） | 角色 B | ✅ `review_b.md`（2026-12-26，修正 6 处文字 + 1 条舍入注） |
| 摘要 | 角色 B 起草 | ✅ `abstract_b.md`（供 A 合并时按模板删减） |

## 报告模板「仓库信息」填写值（与根目录 README 一致）

- 上游原始仓库（fork 来源）：`https://github.com/jamtrott/spmvbench`
- 核心仓库（代码 + commit 历史）：`https://github.com/xu757/spmvbench`
- 资料仓库（文档 / 资料 / 日志）：`https://github.com/xu757/spmvbench-docs`
- 向上游 PR：无

## 数据规则

- 报告中的每个数字必须能追溯到 `../results/raw.csv` 的某一行；
- 图表必须由 `scripts/plot_results.py` 从 `raw.csv` 生成，不接受手改；
- 所有加速比、带宽、Roofline 天花板以实测为准，不引用冒烟数据。

状态：🔶 第 3–6 节草稿均已按 2026-12-26 统一测量机正式数据（`logs/bench-a.md`）回填，待两人合并进报告模板、统一图号并导出 PDF（最终 PDF 交学习通，不放入本仓库）。
