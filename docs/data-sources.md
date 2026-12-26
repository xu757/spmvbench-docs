# 数据与输入来源（出处、版本、许可）

## 1. 代码来源

| 项 | 内容 |
|---|---|
| 上游项目 | `jamtrott/spmvbench` — https://github.com/jamtrott/spmvbench |
| 默认分支 | `main` |
| fork 基线提交 | `a78323d`（2025-07-31，`csrspmv.c: print rows and nonzeros per thread, if verbose output is enabled`） |
| 上游许可 | GPL-3.0-or-later（见上游 `COPYING`；本 fork 延续同一许可） |
| 上游原有文件 | 全部保留且未修改（`csrspmv.c`、`ellspmv.c`、`papi_util.*`、`Makefile` 上游目标等） |

我方新增内容（均为原创，随本 fork 以 GPL-3.0 发布）：

- 核心仓库：`include/csr.h`、`src/csr_io.c`、`src/csr_baseline.c`、`src/spmv_l1.c`、`src/spmv_l2.c`、`src/spmv_l3.c`、`src/format_ell.c`、`src/format_sell.c`、`src/format_bcsr.c`、`tools/spmv_driver.c`、`tests/test_kernels.c`、`win_compat.h`、`Makefile`（本地目标）、`README.additions.md`、`docs/upstream-selection.md`、`scripts/*.py`。
- 上游 `Makefile` 仅为兼容 MinGW/Windows 调整构建分支并新增本地目标；上游两个程序的算法与输出未改。

## 2. 测试矩阵来源

**不使用任何第三方矩阵数据集**。M1–M5 由 `scripts/gen_matrix.py`（核心仓库，角色 B 编写）按固定随机种子 `20261224` 程序生成，结果可完全复现，因此无外部数据许可问题。

| 名称 | 维度 | 每行非零 | 约 nnz | 生成规则 | 用途 |
|---|---|---|---|---|---|
| `M1_small.mtx` | 5,000 × 5,000 | 10 随机 | 5 万 | 行内随机取 10 个不同列号 | 冒烟与正确性快检 |
| `M2_rand10.mtx` | 300,000 × 300,000 | 10 随机 | 300 万 | 同上，规模放大 | 主带宽测试（工作集约 43 MB，超出 30 MB L3） |
| `M3_band32.mtx` | 200,000 × 200,000 | 固定 32 | 640 万 | 列取 `i..i+31 (mod m)` | 行长一致，对 SIMD/展开最友好 |
| `M4_powerlaw.mtx` | 100,000 × 100,000 | 重尾 | 约 200 万 | 对数正态，均值≈20，截断 [1, 2000] | 行长严重不均，检验按 nnz 切分 |
| `M5_grid5pt.mtx` | 700×700 网格（490,000 行） | 5 点模板 | 约 245 万 | 自身 + 上下左右五点差分 | 结构化 PDE 矩阵，局部性代表 |

- 取值：`uniform(0.5, 2.0)`，保留 6 位小数；行内列号升序、行号升序，同一 `(row, col)` 不重复。
- 输入格式：Matrix Market `matrix coordinate real general`（`.mtx`，1-based）。
- 公式向量：`x[j] = 1.0 + 0.001 * (j % 977)`，由驱动生成、不落盘。
- 生成后核对：`data/manifest.json` 记录每个矩阵的 `n, m, nnz, min/median/max_row_len`、`bytes_est` 与 `fill_ratio_pct`；**`.mtx` 文件体积较大（M3 约 150–200 MB），不入库**，按脚本与种子可重建。

> 已落地（2026-12-26）：生成脚本为核心仓库 `scripts/gen_matrix.py`（角色 B，提交 `be55b8c`）；manifest 位于本仓库 `data/manifest.json`，已记录每个矩阵的 `file` 与 `sha256`：
> M1 `7f0eacd1…01c5c`、M2 `24214086…9bb03e`、M3 `3fe3f584…698ab3`、M4 `4de70d0d…3bb19b`、M5 `16c09700…3c6275`（完整值见 manifest）。A 笔记本与角色 B 的 Linux 环境分别生成，5 个 sha256 完全一致。

## 3. 工具链与运行环境

GCC 16.2.0（WinLibs MinGW-w64 UCRT）、GNU Make 4.4.1、Python 3.13.14、Git 2.50.1；Python 绘图使用标准库 + `matplotlib` 3.11.2、`numpy` 2.5.5。详细环境参数见 `logs/env-a.md`，正式测量记录见 `logs/bench-a.md`（协议 `--warmup 5 --repeat 30 --batch 10`）。

## 4. 上游之外的外部资料

- 课程资料《课程项目.pdf》与《项目报告模板.docx》（仅作要求依据，不转入公开仓库）。
- Roofline 模型与 STREAM 带宽基准属公开方法论；报告引用时给出来源。若使用 STREAM 基准程序，其代码来源与许可将另行标注（计划项，当前尚未引入）。
