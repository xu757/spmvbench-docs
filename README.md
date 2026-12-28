# spmvbench-docs — 资料仓库

课程设计「计算机组成与体系结构 · SpMV / CSR 稀疏矩阵向量乘优化」的**资料仓库**：文档、方案、数据来源、实验日志、原始测量数据、图表与报告草稿。

| 仓库 | 地址 | 用途 |
|---|---|---|
| 上游原始仓库（fork 来源） | https://github.com/jamtrott/spmvbench | 课程选题对应的开源项目（GPL-3.0） |
| 核心仓库（fork） | https://github.com/xu757/spmvbench | 代码、实验与复现脚本（C 内核 + Python 脚本） |
| 资料仓库（本仓库） | https://github.com/xu757/spmvbench-docs | 文档、资料、数据来源、实验日志、原始数据与图表 |

## 两仓分工（课程要求：两个 Git 仓库）

| 内容 | 所在位置 | 说明 |
|---|---|---|
| C 内核、驱动、测试、构建 | 核心仓库 `include/` `src/` `tools/` `tests/` `Makefile` | L0–L3 与 L4（ELL / SELL-C / BCSR） |
| 实验与复现脚本 | 核心仓库 `scripts/` | `gen_matrix.py`、`bench.py`、`plot_results.py`、`verify_results.py`、`run_all.py`、`export_tables.py` + `tests/test_scripts.py` + `README.md`；一条命令 `python scripts/run_all.py --build` 可复现全部数据与图 |
| 校验与持续集成 | 核心仓库 `scripts/verify_results.py`、`scripts/ci-workflow.yml` | manifest↔raw↔summary↔figures 独立校验门禁；CI 模板覆盖 `make check`、7 个脚本单测与数据自洽检查（复制到 `.github/workflows/ci.yml` 即启用） |
| 方案与文档 | 资料仓库 `docs/` | 选题记录、最终实施方案、数据来源、分工与讨论记录 |
| 实验日志 | 资料仓库 `logs/` | 环境快照、逐日进展 |
| 矩阵 manifest 与原始测量数据 | 资料仓库 `data/` `results/` | `manifest.json`、`raw.csv`、`summary.csv` |
| 图表 | 资料仓库 `figures/` | 加速比、线程扩展、Roofline |
| 报告 | 资料仓库 `report/` | 草稿、终稿与成品（`final_report.pdf` 29 页、`final_report.docx`） |
| 答辩演示 | 资料仓库 `slides/` | `答辩汇报.pptx`（12 页，数据全部回溯 `report/final_report.md` 与 `results/*.csv`） |

> 核心仓库是上游仓库的 fork，因此它必然包含上游全部原始文件（`csrspmv.c` 等）与我方新增代码；上游原有文件未作修改，改动集中在 `include/`、`src/`、`tools/`、`tests/`、`scripts/`、`Makefile` 与 `README.additions.md`。

## 报告「仓库信息」栏填写值

| 报告栏目 | 填写内容 |
|---|---|
| 上游原始仓库（fork 来源） | `https://github.com/jamtrott/spmvbench` |
| 核心仓库（代码 + commit 历史） | `https://github.com/xu757/spmvbench` |
| 资料仓库（文档 / 资料 / 日志） | `https://github.com/xu757/spmvbench-docs` |
| 向上游 PR | 无（本课设不将 PR 列为主计划；若后续提交再补链接） |

三个仓库一律 public，评分结束后方可转私有。

## 目录结构

```text
spmvbench-docs/
├── README.md                  # 本文件：仓库导航与填写口径
├── docs/
│   ├── project-plan.docx      # 最终实施方案（v2.0）
│   ├── upstream-selection.md  # 上游仓库筛选与实测记录
│   ├── data-sources.md        # 数据与输入来源（出处、版本、许可）
│   ├── collaboration.md       # 分工与协作约定
│   ├── contributions.md       # 分工与贡献明细（提交统计、文件归属、本轮新增工作）
│   └── discussion-log.md      # 项目讨论与决策记录（13 条，按两仓提交、日志与报告整理）
├── logs/
│   ├── env-a.md               # 测量机环境快照（正式数据来源）
│   ├── env-b.md               # 组长的 Linux 容器验证环境（仅脚本可移植性验证，不产生正式数据）
│   ├── bench-a.md             # M1–M5 全网格正式测量记录（组员测量机，batch=10）
│   ├── stream-a.md            # STREAM 带宽实测（Roofline 带宽天花板）
│   ├── peak-a.md              # 双精度 FMA 计算峰值实测（Roofline 计算天花板）
│   ├── isa-a.md               # L0–L4 目标文件汇编指令核验（ISA 证据）
│   ├── 2026-12-24-day0.md     # Day 0 进展记录
│   └── repro-b.md             # 跨平台复现验证记录（Linux 验证环境，55 ok / 79.6 s）
├── data/                      # manifest.json（矩阵规格），.mtx 大文件不入库
├── results/                   # raw.csv / summary.csv（原始测量数据，55 行正式数据）
│   └── validation_b/          # 跨平台复现验证数据集（仅验证用，不进入正式结果）
├── figures/                   # 四张图（三张数据图 + 系统结构图）
├── slides/                    # 答辩汇报.pptx（12 页）+ 讲稿 + README 页面对照表
└── report/                    # 报告草稿、终稿、成品 PDF/DOCX、复核、摘要与附录（附录 A 复现/校验手册、附录 B 完整数据表）
```

## 当前状态

| 项 | 状态 |
|---|---|
| 上游选定与 fork | ✅ 2026-12-24 |
| L0–L3 内核 + `spmv_driver` + 单元测试 | ✅ 已推送核心仓库 |
| L4（ELL / SELL-C / BCSR） | ✅ 已推送核心仓库 |
| 最终实施方案 | ✅ `docs/project-plan.docx` |
| 数据来源说明 / 环境快照 | ✅ 见 `docs/data-sources.md`、`logs/env-a.md` |
| STREAM 带宽实测（Roofline 带宽天花板） | ✅ 见 `logs/stream-a.md`：Copy 25.2 GB/s / Triad 21.4 GB/s |
| FMA 计算峰值实测（Roofline 计算天花板） | ✅ 见 `logs/peak-a.md`：AVX2 单线程 70.4 Gflops / 24 线程约 0.91 Tflops，拐点约 36–43 flop/byte |
| 内核 ISA 指令核验 | ✅ 见 `logs/isa-a.md`：L0 纯标量、L2/ELL/SELL 含 gather+FMA、L1/L3 仅 128-bit SLP、BCSR 无 FMA |
| M1–M5 矩阵与 manifest | ✅ `data/manifest.json`（组长提交 `scripts/gen_matrix.py`；组员本机重生成 sha256 与组长的 Linux 结果一致） |
| 全网格测量与原始数据 | ✅ `results/raw.csv`、`summary.csv`：55 行，55 ok / 0 error，组员测量机 `--warmup 5 --repeat 30 --batch 10`，记录见 `logs/bench-a.md` |
| 图表与报告 | ✅ `figures/` 三张数据图已由本机正式数据重生成，另有系统结构图 `fig_system.png`；**终稿 `report/final_report.md` 已按课程模板六节合并**（2026-12-26）；原草稿 `draft_a.md`、`section3_6_draft.md` 保留备查。已填姓名/学号；成品 `report/final_report.pdf`（29 页）与 `report/final_report.docx` 已入库（2026-12-28 由组员重新排版、WPS 导出） |
| 复现、校验与 CI | ✅ 核心仓 `scripts/run_all.py` 一条命令流水线、`scripts/verify_results.py` 数据门禁（55 ok / 0 error / max_rel_err 1.117e-15，PASS）、7 个脚本单测、GitHub Actions CI 模板 `scripts/ci-workflow.yml`；跨平台验证见 `logs/repro-b.md` |
| 报告附录（答辩补充） | ✅ `report/appendix_repro.md`（附录 A 复现/校验/CI 手册）、`report/appendix_data.md`（附录 B 完整 55 行数据表，由 `export_tables.py` 生成）；不改动已导出 PDF 正文 |
| 答辩演示 PPT | ✅ `slides/答辩汇报.pptx`（12 页学术风，含图 2-1 与图 4-1/4-2/4-3，页面对照见 `slides/README.md`） |
| 讨论与决策记录 | ✅ `docs/discussion-log.md`（时间线 + 13 条逐条记录，依据两仓 commit 与日志整理） |
| 分工与贡献明细 | ✅ `docs/contributions.md`（两人技术线、提交统计、文件与代码规模、本轮新增工作、工作时长对照） |
