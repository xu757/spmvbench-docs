# 项目讨论与决策记录

- 成员：组长 李娴灵（GitHub `030LING`）、组员 邓雅榕（GitHub `xu757`）
- 记录范围：2026-12-24（Day 0）至 2026-12-28
- 最后更新：2026-12-28（资料仓至 `18b695e`，核心仓至 `02ba17f`）

## 一、时间线汇总

| 日期       | 议题                 | 决定摘要                                                                                             | 依据                                                                   |
| -------- | ------------------ | ------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------- |
| 12-24    | 选题与上游仓库            | 在题目（五）中选 SpMV / CSR，选定 fork `jamtrott/spmvbench`                                                 | `docs/upstream-selection.md`、`logs/2026-12-24-day0.md`               |
| 12-24    | 数据来源与许可            | 不使用第三方矩阵数据集；M1–M5 由固定种子程序生成；沿用上游 GPL-3.0；`.mtx` 大文件不入库                                           | `docs/data-sources.md`、`data/manifest.json`                          |
| 12-24/25 | 分工调整               | L4 C 内核与驱动改由组员（邓）承担；组长（李）转向 Python 评测、数据校验、复现与报告复核                                               | `docs/collaboration.md`、`docs/contributions.md`                      |
| 12-25    | 边界与重复条目语义          | 重复/乱序 CSR 条目、ELL/SELL 填充上限等边界行为用测试固定（24 项检查）                                                     | commit `764f65e`、`README.additions.md`、`logs/env-b.md`               |
| 12-26    | 正式数据用哪台机器          | 正式数据只用组员（邓）的 Windows 统一测量机；Linux 5 vCPU 容器数据（李）仅作可移植性与 sha256 验证，不进报告                            | `logs/env-b.md`、`logs/bench-a.md`、`logs/repro-b.md`                  |
| 12-26    | 计时抖动与 batch 协议     | `batch=1` 试测噪声过大、两次作废；改为 `--warmup 5 --repeat 30 --batch 10`，以 `median_ms` 为主指标并报告 `std_rel_pct` | `logs/bench-a.md`、commit `8bdc83e`、`c7e3c8b`                         |
| 12-26    | M4 的 ELL 是否报 error | 预期触发 1.2 亿槽位上限，实测槽位约 54.2 M、填充 2716.1% 正常返回；报告按实测改写                                              | `report/final_report.md` §3.5、§4.8、§6.2                              |
| 12-26    | 加速比口径与舍入           | 统一以 `summary.csv` 四位小数再舍入到三位；M5 L1/L3@8 的 0.001 边界加注说明，不改为 raw 直算                                | `report/review_b.md` §0、§7                                           |
| 12-26    | 组长复核修正             | 修正 6 处文字 + 1 条舍入注（3 处图文口径、2 处机制描述、1 处 $k^*$ 末位）                                                  | `report/review_b.md` §7、§8                                           |
| 12-26    | 终稿结构与排版            | 按课程模板合并六节，统一图号，§6 如实写 AI 使用                                                                      | `report/README.md`、`report/final_report.md`                          |
| 12-27    | 复现工程化与附录           | 新增校验门禁、一键流水线、单测与 CI 模板；附录 A/B 单独入库，不改动终稿 PDF 正文                                                  | 核心仓 `scripts/`、commit `118962d`…`02ba17f`、`report/appendix_repro.md` |
| 12-27    | 工作量与提交统计口径         | 组长侧增加可核对产出（校验、流水线、附录、PPT）；提交数按完整克隆的 `git shortlog` 统计                                            | `docs/contributions.md`（`20929b0`）                                   |
| 12-27    | 材料完善               | 制作 PPT，全部数字回溯 `final_report.md` 与 `results/*.csv`                                                | `slides/README.md`、commit `b6e45db`、`a21c5e9`                        |
| 12-28    | 终稿修订与成品入库          | §1.2 选题理由改写为连贯段落；29 页终稿 PDF/DOCX 入库；README 状态同步                                                  | commit `e2ec672`、`18b695e`、`report/README.md`                        |

## 二、逐条记录

### 1. 选题与上游仓库（12-24）

在课程题目（五）中，比较了 5 个候选（`jamtrott/spmvbench`、`luuhwy/VNEC`、`atmughrabi/OpenGraph`、`Cagnurt/HPC-SpMV-with-BCSR-form`、`CMU-SAFARI/SparseP`）。最终选 `jamtrott/spmvbench`：自带 Matrix Market 读取、CSR/ELL 与 OpenMP，缺少显式 x86 SIMD 内核，改动空间真实；其余候选分别需要下载大型数据集、依赖 MPI 或专用硬件、或体量过大。同时确定 fork 基线为上游 `a78323d`，上游原有文件不改。

**结论**：fork `jamtrott/spmvbench` 作为核心仓库；向上游提交 PR 只列作可选加分项，不阻塞主线（当时评估作者响应速度未知）。**依据**：`docs/upstream-selection.md`。

### 2. 数据来源与许可（12-24）

不使用第三方稀疏矩阵数据集，全部测试矩阵由 `scripts/gen_matrix.py` 按固定种子 `20261224` 生成，避免外部数据下载与许可问题；输出 `data/manifest.json` 记录规格与 SHA-256。`.mtx` 文件体积大（约 304 MB），不入库，按种子和脚本可重建。代码沿用上游 GPL-3.0 许可，并在 `docs/data-sources.md` 中标明上游与原创部分。

**结论**：数据自生成、可重建；`.mtx` 不入库、由 `manifest.json` 锁定；许可延续 GPL-3.0。**依据**：`docs/data-sources.md`、`data/manifest.json`。

### 3. 分工调整（12-24/25）

实施方案原写 L4 格式与 `run_bench` 由组长（李）负责；实际推进中发现 L4 三种格式（ELL / SELL / BCSR）与驱动同属 C 内核线，拆开交接成本高，改由组员（邓）集中完成。组长转而在评测链路、数据校验、跨平台验证、报告复核与附录一侧补齐。

**结论**：L4 C 内核与驱动归组员；评测脚本、校验/复现工程化、附录与复核归组长；分工记录进 `docs/collaboration.md` 与 `docs/contributions.md`。**依据**：`docs/collaboration.md`、`docs/contributions.md` §1。

### 4. 边界与重复条目的语义（12-25）

讨论并固定了若干输入边界行为：CSR 中重复列或乱序条目不应崩溃、ELL/SELL 补零超上限（1.2 亿槽位）返回 `-2`、非法 CSR（行指针回退等）应拒绝、SELL 尾片处理等。这些约定直接固化为 `tests/test_edge_cases.c` 的 24 项检查，并在 `logs/env-b.md` 的 Linux 构建中复验通过。

**结论**：边界行为以测试为准，不靠口头约定；24 checks / 0 failed。**依据**：commit `764f65e`、`README.additions.md`、`logs/env-b.md`。

### 5. 正式数据用哪台机器（12-26）

组长先在 Linux 5 vCPU 容器跑出过一套 55 行数据和图。对比后发现：不随平台变化的量（矩阵 SHA-256、`fill_ratio_pct`、`max_rel_err` 1.117e-15、0 error）完全一致，但时间类指标差异大（该容器最佳为 4 线程、且 8/16 线程属于超订）。统一测量机约定为组员（邓）的 i7-14650HX 笔记本（8P+8E，30 MB L3）。

**结论**：Linux 数据仅作脚本可移植性与跨平台一致性验证，不进入正式报告；正式 `raw.csv`、`summary.csv`、三张图与正文数值全部用 Windows 统一测量机的数据。**依据**：`logs/env-b.md` 顶部说明、`logs/bench-a.md`、`logs/repro-b.md`。

### 6. 计时抖动与 batch 协议（12-26）

第一次正式数据试测（`batch=1`）时，Windows 后台进程（实测后台游戏占用约 2 个逻辑核）导致 55 行中仅 7–9 行 `std_rel_pct ≤ 10%`，数据作废；关闭后台重负载后仍存在定时器抖动。组员（邓）在驱动增加 `--batch N`，每个样本连续执行 N 次核函数并折算单次耗时，组长（李）同步在 `bench.py` 透传该参数。

**结论**：正式协议定为 `--warmup 5 --repeat 30 --batch 10`，`raw.csv` 增加 `batch` 列；以 `median_ms` 为主指标，同时在报告 §3.4/§3.5 披露 `std_rel_pct` 分布（中位数 10.33%、最大 39.0%）。**依据**：`logs/bench-a.md`、commit `8bdc83e`、`c7e3c8b`、`report/final_report.md` §3.5。

### 7. M4 的 ELL 是否报 error（12-26）

设计阶段预期 M4 行长重尾可能触发 ELL 1.2 亿槽位上限而返回 `error`。实测 M4 最大行长 542、总槽位约 54.2 M（< 120 M），ELL 以 2716.1% 填充率正常返回，`status:"ok"`。

**结论**：以实测为准，报告不再写“M4 ELL 可能 error”，改为记录“未触发上限、正常返回、但填充导致 0.052× 负优化”；该纠偏写入 §6.2 的实例。**依据**：`report/final_report.md` §3.5、§4.8、§6.2。

### 8. 加速比口径与舍入（12-26）

复核 72 个可复算单元格时，发现 2 处 `summary.csv` 四位小数再舍入与 `raw.csv` 直算差 0.001（M5 L1：0.956 vs 0.955；M5 L3@8：3.331 vs 3.330）。讨论两种口径后决定：**不**逐处改成 raw 直算（会牵动 §4.2/§4.3/§5.2/§6.1/§6.3 与 `bench-a.md` 十余处），统一沿用 `summary.csv` 四位小数再舍入，并在 §3.4 加舍入注。

**结论**：加速比以 `summary.csv` 为准；边界值加注说明。**依据**：`report/review_b.md` §0、§7 第 6 条。

### 9. 组长复核中的 6 处文字修正（12-26）

组长独立复核后提出 6 处修改：① §2.2 对 L2 的加载描述按 `src/spmv_l2.c` 改为“4 个 `double` 的 colidx（128-bit）gather + `val` 256-bit 向量加载”；② §4.3 的 L3@1 区间补“排除 M1（1.826×）”；③ §4.4 M3 BCSR 的 $\eta$ 0.604→0.603；④ §4.5/§4.6 Roofline 只画 Copy 一条斜线、图注未写机型，文字改为与图一致；⑤ §6.1 第 2 条删“M4/M5 上 L2 反而低于 L1”的失实表述；⑥ §3.4 加舍入注。另留 4 条遗留建议（Triad 第二条斜线、raw 直算口径等）不阻塞交付。

**依据**：`report/review_b.md` §7、§8。

### 10. 终稿结构与排版口径（12-26）

按课程模板要求：正文六节（背景与选题、方法与系统结构、实验设置、结果与分析、结论、AI 使用说明）；成员姓名与学号按组长/组员填写；图统一编号为图 2-1、图 4-1～4-3；表按章编号；AI 使用情况由双方确认后写入 §6。

**结论**：终稿六节、图号统一；12-26 初版为 28 页 PDF，12-28 由组员重新排版并用 WPS 导出 29 页成品（`report/final_report.pdf` 与 `report/final_report.docx`，见第 13 条），此前 28 页版不再使用。附录 A/B 作为答辩补充另存，不改动终稿 PDF 正文。**依据**：`report/README.md`、`report/final_report.md`。

### 11. 复现工程化、附录与 CI（12-27）

组长提出并落地：独立校验脚本 `verify_results.py`（manifest↔raw↔summary↔figures，退出码 0/1）、一键流水线 `run_all.py`、附录导出 `export_tables.py`、7 个脚本单测；跨平台验证用 Linux 环境按同协议重跑 55 次（55 ok / 79.6 s）。CI 方面以模板 `scripts/ci-workflow.yml` 入库并在 README 说明复制启用方法。

**结论**：校验 PASS、7 单测 OK；CI 以模板形式入库，未实际启用。附录 A（复现手册）与附录 B（55 行数据表）另存。**依据**：核心仓 `scripts/`、commit `118962d`…`99a6793`、`report/appendix_repro.md`、`report/README.md`。

### 12. 工作收尾与材料准备（12-27）

组长侧新增可核对产出：数据校验、复现工程化、附录 A/B、跨平台验证记录、PPT 与讲稿；组员侧负责 C 内核、微基准、正式测量、终稿合并与排版导出。提交统计以完整克隆的 `git shortlog -sne origin/main` 为准。

**结论**：双方工作量已对齐；PPT 与讲稿入库 `slides/`，所有数字回溯 `final_report.md` 与 `results/*.csv`。**依据**：`docs/contributions.md`（`20929b0`）、`slides/README.md`、commit `b6e45db`、`a21c5e9`。

### 13. 终稿修订与成品入库（12-28）

终稿在 12-26/27 版基础上做了两处调整：一是重写 §1.2“为什么选这个题”，把四条要点式短句改为连贯段落，并补上通向 §1.3 的过渡句；二是由组员在 WPS 中重新排版并导出 29 页 PDF，与 Word 源文件一并作为终稿成品入库。

**结论**：终稿以 `report/final_report.pdf` 为准；`report/final_report.md`、`report/submission_box.md` 与 `docs/contributions.md` 的页数/状态同步更新；成品与报告说明已入库。**依据**：commit `e2ec672`、`18b695e`、`report/README.md`。

*本记录由组长根据两仓库已有材料整理，未改动任何数值、CSV、图与已提交文件。*
