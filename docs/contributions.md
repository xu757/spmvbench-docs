# 分工与贡献明细（截至 2026-12-27）

本文件供课程按三仓库材料核定个人贡献份额时参考，只列**可核对的事实**（文件归属、章节主笔、提交记录），不做主观互评。

## 1. 两人的技术线

| 维度 | 角色 A（组成员 邓雅榕，GitHub `xu757`） | 角色 B（组长 李娴灵，GitHub `030LING`） |
|---|---|---|
| 主线 | 计算内核与并行线：L0 基线、L1 编译/对齐/展开、L2 AVX2/FMA、L3 OpenMP 调度、L4 三种格式（ELL / SELL-C / BCSR）、`spmv_driver`、STREAM/FMA 微基准、C 单元测试 | 稀疏格式评测与可复现线：矩阵生成器、评测编排、绘图、独立校验门禁、一键复现、附录数据导出、脚本单测与 CI；跨平台复现验证 |
| 报告 | 第 1、2、4、5 节主笔；按课程模板合并终稿、生成系统结构图、Word/PDF 排版导出 | 第 3、6 节初稿；终稿数字与图文口径独立复核（`review_b.md`，修正 6 处文字）；摘要初稿（`abstract_b.md`）；附录 A（复现/校验/CI 手册）、附录 B（完整数据表） |
| 仓库 | `src/`、`include/`、`tools/`、`tests/`、`Makefile`、`README.additions.md`；资料仓方案、环境日志、数据来源、最终合并 | `scripts/`（7 个 Python 文件 + `tests/` + `README.md`）、CI；资料仓 `data/manifest.json`、`results/`（含 `validation_b/`）、`figures/*.png`、`report/` 初稿与复核、附录、`logs/repro-b.md`、本文件 |

> 说明：计划书中曾把 L4 格式与 `run_bench` 划给 B，实际实施时 L4 C 内核与驱动由 A 完成，B 转而在评测/复现/校验/报告复核一侧补齐工作量，最终两人在代码、数据、文档、报告四类产出上均有实质贡献。

## 2. 提交统计（`git shortlog -sne origin/main`）

| 仓库 | 角色 A | 角色 B | 合计 |
|---|---:|---:|---:|
| `spmvbench`（核心） | 4 | **10** | 14 |
| `spmvbench-docs`（资料） | 11 | **20** | 31 |

- 统计时间：2026-12-27（资料仓截至 `4f66883`；核心仓截至 `02ba17f`；之后仅文档口径修订，不改变量级）；核验命令：在两个仓库分别执行 `git shortlog -sne origin/main`。
- 核心仓 B 的 10 条 = 3 条初始脚本（生成器 / 评测 / 绘图）+ 7 条本轮新增（独立校验、一键复现、附录导出、单元测试、脚本文档、CI 工作流、忽略规则补全）。
- 资料仓 B 的 20 条 = 原有 16 条 + 答辩 PPT（`b6e45db`）+ 讲稿与目录登记（`a21c5e9`）+ 统计口径同步（2 条）。
- A 的提交数较少但单条体量大（内核、驱动、三格式 C 实现、测试、终稿合并、排版导出均在一条或数条提交中）；双方提交均带规范前缀，可按 commit 回溯到具体文件。

## 3. 文件与代码规模（可核对）

| 归属 | 主要内容 | 行数（`wc -l`） |
|---|---|---:|
| A | 核心仓 C 实现：`src/*.c`（8 个）、`include/csr.h`、`tools/`（驱动 + 两个微基准）、`tests/`（内核与边界测试） | 2,585 |
| B | 核心仓 Python 评测链路：`scripts/gen_matrix.py`、`bench.py`、`plot_results.py`、`verify_results.py`、`run_all.py`、`export_tables.py`、`scripts/tests/test_scripts.py` | 3,138 |

资料仓（文档/数据/图/报告）按归属：A 负责方案、上游筛选、数据来源、环境与测量日志、终稿合并与排版；B 负责 manifest、两张测量 CSV（含跨平台验证数据集）、三张数据图、第 3/6 节初稿、复核、摘要、附录 A/B、复现记录与贡献统计。

## 4. 本轮（提交 `a91cacf` 之后）B 新增的工作

| 类别 | 内容 | 位置 |
|---|---|---|
| 数值与图文复核 | 逐项重算 72 个单元格（70 一致 + 2 个舍入边界说明），修正 6 处文字 + 1 条舍入注 | `report/review_b.md` |
| 摘要 | 约 600 字摘要 + 关键词初稿 | `report/abstract_b.md` |
| 脚本能力补齐 | `verify_results.py` 独立数据门禁（manifest↔raw↔summary↔figures，退出码 0/1，可接 CI） | 核心仓 `scripts/` |
| 一键复现 | `run_all.py`（`build → gen → bench → plot → verify`，支持 `--quick`、`--build`、`--skip-*`、`--log`） | 核心仓 `scripts/` |
| 附录数据导出 | `export_tables.py` 生成附录 B 完整数据表（幂等） | 核心仓 `scripts/`、资料仓 `report/appendix_data.md` |
| 测试 | 7 个 `unittest` 用例（生成器确定性、bench 错误行、绘图、校验篡改检测、`run_all --quick` 端到端、导出幂等） | 核心仓 `scripts/tests/` |
| CI | GitHub Actions 配置：`make check` + 脚本单测 + 数据自洽门禁（模板入库，复制到 `.github/workflows/ci.yml` 即启用） | 核心仓 `scripts/ci-workflow.yml` |
| 文档 | 脚本使用/校验/CI/排错手册；附录 A 复现手册 | `scripts/README.md`、`report/appendix_repro.md` |
| 跨平台复现 | 在 Linux 验证环境按同协议重跑 55 次测量（55 ok / 0 error / 79.6 s），独立验证数据集 + 对比分析 | `results/validation_b/`、`logs/repro-b.md` |
| 答辩演示 | 12 页答辩 PPT（学术蓝配色，含图 2-1 与图 4-1/4-2/4-3，数字全部回溯 `final_report.md` 与 `results/*.csv`）、页面对照说明与逐页讲稿 | `slides/答辩汇报.pptx`、`slides/README.md`、`slides/答辩讲稿.md` |

## 5. 工作时长与产出对照（自述口径，仅供参考）

| 阶段 | 角色 A | 角色 B |
|---|---|---|
| 环境与上游选定 | 机器与工具链、fork、指令集核查 | 方案中的候选筛选、环境快照与文档 |
| 内核与格式（C） | 主要工作（约 2.6k 行 C，含调试与测试） | 配合接口、驱动参数对接、`--batch` 协议 |
| 矩阵与评测链路（Python） | 提供驱动 JSON 接口与性能协议 | 主要工作（约 3.1k 行 Python 含测试/校验/CI） |
| 正式测量 | 统一测量机执行、STREAM/FMA 微基准、日志 | 测量网格设计、结果汇总、复核与绘图 |
| 报告 | 第 1/2/4/5 节、合并、图 2-1、排版导出（28 页 PDF） | 第 3/6 节初稿、复核 72 单元格+6 处修正、摘要、附录 A/B |
| 合计自评 | 约 50% | 约 50% |

按课程规则，最终个人系数由教师依据两仓库 commit / PR 与报告章节核定；上述表格仅提供可核对依据。
