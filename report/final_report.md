# 《计算机组成与体系结构》课程项目报告

**题目编号与名称**：#__（SpMV / CSR 稀疏矩阵向量乘的分层优化与格式对比）

**队员信息**（贡献份额无需填写，将由教师侧 AI 分析三仓库 commit / PR 历史核定）

| 角色 | 姓名 | 学号 |
|---|---|---|
| 组长 | （待填） | （待填） |
| 组员 1 | （待填） | （待填） |
| 组员 2 | —（两人组） | — |

**仓库信息**（三仓库一律 public，评分结束后方可转私有）

| 仓库 | URL |
|---|---|
| 上游原始仓库（fork 来源） | `https://github.com/jamtrott/spmvbench` |
| 核心仓库（代码 + commit 历史） | `https://github.com/xu757/spmvbench` |
| 资料仓库（文档 / 资料 / 日志） | `https://github.com/xu757/spmvbench-docs` |
| 向上游 PR | 无 |

> 终稿说明：本稿由角色 A 的 `report/draft_a.md`（原第 1、2、4、5 节）与角色 B 的 `report/section3_6_draft.md`（原第 3、6 节）按课程模板的六节结构合并；全部数值回溯到 `results/raw.csv` / `summary.csv`、`data/manifest.json` 与 `logs/`。

---

## 一、背景与选题

### 1.1 问题定义

稀疏矩阵向量乘（SpMV）计算 $y = Ax$，其中 $A\in\mathbb{R}^{n\times m}$ 绝大多数元素为零。工程上通常以压缩稀疏行（CSR）存储：

- `val[k]`：第 $k$ 个非零元的值（8 字节 `double`）；
- `colidx[k]`：其列号（4 字节 `int32`）；
- `rowptr[i] .. rowptr[i+1]-1`：第 $i$ 行非零元在 `val`/`colidx` 中的区间（`n+1` 个 8 字节下标）。

核心循环为 `for k in row i: sum += val[k] * x[colidx[k]]`：每非零元 2 次浮点运算、至少 12 字节元数据，并伴随一次间接访存 `x[colidx[k]]`。

### 1.2 为什么选这个题

1. **典型的访存受限（memory-bound）内核**：算术强度低，性能由存储层次、带宽与局部性决定，正好覆盖 Cache、SIMD、多核、Roofline 等课程知识点。
2. **优化空间清晰、可分层验证**：从编译参数/展开/预取（指令级并行）→ AVX2/FMA 向量化（SIMD 与 gather 代价）→ OpenMP 多核与负载均衡（Amdahl、混合核）→ 存储格式变换（ELL / SELL-C / BCSR，填充率与局部性权衡）。
3. **真实负载广泛**：共轭梯度等迭代法、图计算、PDE 离散、HPCG 等都以 SpMV 为热点；“每元数据流量高 + 间接访存”的特征适合作为体系结构案例。
4. **实验可控**：上游 `jamtrott/spmvbench`（GPL-3.0）提供 Matrix Market 读取、CSR/ELL 与 OpenMP 基础设施，但 x86 侧没有显式 AVX2/FMA 内核；我方在 fork 上新增独立可控的内核与单行 JSON 测量入口，不改变上游程序，便于做严格消融。

### 1.3 基础版与进阶版的范围界定

- **基础版（L0–L3）**：在单机 CPU 上以固定 L0 标量 CSR 基线（`-O2`）为分母，按编译单元隔离地实现 L1 标量调优、L2 AVX2 gather+FMA、L3 OpenMP 多核（按 nnz 前缀和切分），并配套统一测量驱动、正确性门禁、STREAM 带宽与 FMA 峰值微基准及 ISA 汇编核验。
- **进阶版（L4）**：实现 ELL、SELL-C（每片 32 行）与 BCSR（4×4 稠密块）三种存储格式（单线程内核），量化填充率、转换成本摊销点 $k^*$ 与结构适用边界。
- **明确不做 / 边界**：不做 GPU 与多机；Windows 11 家庭版无可用 `perf` 硬件计数器，改用“实测 STREAM 带宽 + 实测 FMA 峰值”构造 Roofline，并以汇编核验作为旁证；向上游 PR 未列入主计划（当前为“无”）。
- **目标**：在同一台笔记本、同一工具链、同一测量协议下，逐层测出 L1–L4 的加速比、带宽利用率与扩展性，并用 Roofline 与实测数据解释每一层的收益与失效原因。

---

## 二、方法与系统结构

### 2.1 基线系统与运行方式

- **上游基线**：`jamtrott/spmvbench`（GPL-3.0-or-later；fork 基线提交 `a78323d`，2025-07-31）。上游原有文件（`csrspmv.c`、`ellspmv.c`、`papi_util.*` 等）全部保留且未修改算法；仅对 `Makefile` 做兼容 MinGW/Windows 的构建分支调整并新增本地目标。我方新增代码（`include/csr.h`、`src/csr_io.c`、`src/csr_baseline.c`、`src/spmv_l1.c`、`src/spmv_l2.c`、`src/spmv_l3.c`、`src/format_ell.c`、`src/format_sell.c`、`src/format_bcsr.c`、`tools/spmv_driver.c`、`tools/bw_stream.c`、`tools/cpu_peak.c`、`tests/test_kernels.c`、`tests/test_edge_cases.c`、`win_compat.h`、脚本 `scripts/*.py`）随 fork 以同一许可发布。
- **输入**：Matrix Market `matrix coordinate real general`（`.mtx`，1-based）；向量 $x$ 由驱动生成 $x[j] = 1.0 + 0.001\cdot(j \bmod 977)$，不落盘。
- **单次测量入口**：`tools/spmv_driver` 每次测一个「矩阵 × 配置 × 线程数」，输出一行 JSON（含 `median_ms`、`p95_ms`、`std_rel_pct`、`gflops`、`bw_gbs`、`max_rel_err`、`convert_ms`、`fill_ratio_pct`、`status` 等）：
  `spmv_driver --mtx data/<name>.mtx --config <C> --threads <T> --warmup 5 --repeat 30 --batch 10 --id <name>`。
- **批量评测与绘图**：`scripts/bench.py` 顺序调度 5 个矩阵 × 11 个配置（55 次测量），解析 JSON 写 `results/raw.csv` 与 `results/summary.csv`；`scripts/plot_results.py` 仅从 `raw.csv` 生成三张数据图（加速比、线程扩展、Roofline）。
- **构建**：Windows 下使用 `mingw32-make`；`mingw32-make check` 依次构建并运行 `test_kernels`、`test_edge_cases`、微基准自检与 7 个配置的驱动冒烟。Linux 侧的构建参数差异与验证记录见 `logs/env-b.md`。

### 2.2 Roofline 预期：SpMV 处于带宽受限区

按字节口径（详见 §2.4 与核心仓库 `README.additions.md`），CSR 的流量为

$$\text{bytes}=12\,\text{nnz}+8(n+1)+8m+8n,\qquad \text{flops}=2\,\text{nnz},\qquad AI=\frac{2\,\text{nnz}}{\text{bytes}}.$$

当 $n=m$ 且每行约 10 个非零元时，$AI\approx 2/(12+1.6)\approx0.15\ \text{flop/byte}$。本机 STREAM 实测持续带宽为 **Copy 25.226 GB/s / Triad 21.398 GB/s**（`logs/stream-a.md`；单通道 DDR5-5600 理论 44.8 GB/s）。据此：

- 算力天花板由同机 FMA 微基准实测（`tools/cpu_peak`，`logs/peak-a.md`）：标量单线程 **17.7 Gflops**、AVX2 单线程 **70.4 Gflops**（恰为 4 倍，说明单线程受同一 FMA 发射率限制）、AVX2 24 逻辑线程全开 **约 0.91 Tflops**（多次重复 0.85–0.97 Tflops，std 7–11%）；16 线程 0.71 Tflops。
- Ridge Point（计算峰值 / 实测带宽）= $913/25.2\approx36\ \text{flop/byte}$（乐观）～ $913/21.4\approx43\ \text{flop/byte}$（保守）；SpMV 的 $AI\approx0.15$ 比拐点低约 240 倍，**深处于带宽受限区，瓶颈在内存而非浮点单元**。
- 带宽受限区内的性能上限约为 $25.2\times0.15\approx3.8\ \text{Gflops}$（乐观）或 $21.4\times0.15\approx3.2\ \text{Gflops}$（Triad 保守），即有效带宽天花板决定了所有基础层级的加速比上限。

由此可见：减少实际流量、提高 Cache/行缓冲局部性、或把可用带宽吃满的优化才是主要收益来源；单纯提高浮点吞吐（更多 FMA）对带宽受限的 CSR 帮助有限。这也预示了 L2（AVX2 gather）在随机稀疏结构上收益有限，而 L3 多核与 L4 格式在特定结构上收益更明显——正式结论以第四节实测为准。

### 2.3 分层优化设计（每层一个独立编译单元/文件）

**表 2-1　L0–L4 分层设计、编译参数与考察点**

| 层级 | 文件 | 编译参数 | 设计要点 | 主要考察点 |
|---|---|---|---|---|
| L0 基线 | `src/csr_baseline.c` | `-O2` | 教科书式标量循环，固定为加速比分母 | 指令执行、基准稳定性 |
| L1 标量调优 | `src/spmv_l1.c` | `-O3 -march=native -funroll-loops` | `restrict` 指针、4 路独立累加器展开、行尾标量收尾 | ILP、编译器优化、数据相关 |
| L2 SIMD | `src/spmv_l2.c` | `-O3 -march=native -mavx2 -mfma` | 5 个 `double` 的 `colidx` 用 `_mm256_i32gather_pd` 收集 `x`，`_mm256_fmadd_pd` 广播 `val` 累加；2 个向量累加器、8 元素展开；非 AVX2 时回退 L1 | SIMD 数据级并行、gather 代价、寄存器压力 |
| L3 多核 | `src/spmv_l3.c` | `-O3 -march=native -funroll-loops -fopenmp` | 先对行做 nnz 前缀和，线程在 `rowptr` 上二分切分区间，各线程承担近似相等的非零元数；行内同 L1 | 多核并行、负载均衡、Amdahl、内存带宽争用 |
| L4 · ELL | `src/format_ell.c` | `-O3 -march=native -funroll-loops` | 所有行补零到最长行，列主序 `[slot j][row i]`；AVX2 gather + FMA 沿行向量化；$\text{fill}=\frac{n\cdot \text{maxlen}}{\text{nnz}}$ | 向量化友好布局、填充膨胀 |
| L4 · SELL-C | `src/format_sell.c` | 同上 | 每 $C=32$ 行一片，按片内最长行补齐，布局 `[slice][slot j][c]`；尾片标量处理 | 降低 ELL 的全局最大行长惩罚、分片局部性 |
| L4 · BCSR | `src/format_bcsr.c` | 同上 | $4\times4$ 稠密块 CSR，仅存含非零的块，块内列主序 `[c][r]`；一个 `x[col]` 广播到 4 行累加器；块行内排序构造 | 块稀疏结构、填充率与计算/访存权衡 |

设计原则：

- **参数隔离**：每个层级独立 `.c` 单独设定编译参数，避免 `-O3 -march=native` 污染 L0 基线；对比的是“真实工程中可分别开启的优化”。
- **单一变量**：L1/L2 为单线程；L3 只加 OpenMP；L4 三种格式均为单线程内核，专门隔离“存储格式”的影响；CSR→格式转换耗时单独测记 `convert_ms`，不计入 `median_ms`。

### 2.4 L4 格式的流量与填充权衡

**表 2-2　L4 三种格式的存储量、流量口径与填充膨胀**

| 格式 | 存储量 `stored` | 流量口径 | 填充膨胀 |
|---|---|---|---|
| ELL | $n\cdot\max_i\text{len}(i)$ | $12\cdot\text{stored}+8m+8n$ | 受全局最长行支配；重尾矩阵可能极大 |
| SELL-C | $\sum_s \text{maxlen}_s\cdot C$ | $12\cdot\text{stored}+8(n_{\text{slices}}+1)+8m+8n$ | 仅受片内最长行支配，缓解重尾 |
| BCSR | $16\cdot n_{\text{blocks}}$ | $8\cdot\text{stored}+4n_{\text{blocks}}+8(nb_{\text{rows}}+1)+8m+8n$ | 取决于块内非零密度；随机矩阵上可能灾难性膨胀 |

保护措施：ELL/SELL 补零槽位上限 1.2 亿（约 1.44 GB），超限返回 `status:"error"` 而不耗尽内存；BCSR 在随机稀疏矩阵上的高填充预期会导致明显负优化，这一“失效案例”本身将作为报告归因分析的一部分（见 §4.8）。

### 2.5 系统结构图与数据流

![图 2-1　SpMVBench 分层内核、测量驱动与评测数据流](../figures/fig_system.png)

**图 2-1　SpMVBench 分层内核、测量驱动与评测数据流**（图中英文标签）。左：由 `scripts/gen_matrix.py` 生成 M1–M5 矩阵（Matrix Market）与 `data/manifest.json`；中：每层一个独立编译单元的 C 内核（L0 `csr_baseline.c`、L1 `spmv_l1.c`、L2 `spmv_l2.c`、L3 `spmv_l3.c`、L4 `format_ell.c`/`format_sell.c`/`format_bcsr.c`）与 `tools/spmv_driver`（v0.3.0，`--warmup 5 --repeat 30 --batch 10`，每次输出单行 JSON）；右：`scripts/bench.py` 汇总为 `results/raw.csv`（55 行 × 19 列）与 `results/summary.csv`，`scripts/plot_results.py` 读取 `raw.csv` 并接收 `bw_stream`/`cpu_peak` 的实测屋顶参数（`--stream-gbs 25.226 --peak-gflops 913.8`）后生成三张数据图；底部：`mingw32-make check` 作为每个内核与驱动的构建/测试门禁。

两仓分工与数据流对应：核心仓库保存 C 内核、驱动、测试与 Python 脚本；资料仓库保存 `data/manifest.json`、`results/*.csv`、`figures/*.png`、`logs/`、`docs/` 与本报告。`.mtx` 矩阵约 304 MB，由种子重建、不入库。

---

## 三、实验设置

### 3.1 测试矩阵与数据来源

测试集由 5 个合成矩阵 M1–M5 组成，覆盖“随机间接访存 / 规则带状 / 重尾不均 / 结构化 PDE 网格”四类典型稀疏结构，从小规模冒烟到超出 L3 容量的工作集。全部矩阵为方阵（$n=m$）、非对称、非零元取值 $U(0.5,2.0)$ 并保留 6 位小数，由核心仓库 `scripts/gen_matrix.py` 按固定种子 `20261224` 生成；规格与统计见 `data/manifest.json`。

**表 3-1　M1–M5 测试矩阵规格（数据来源：`data/manifest.json`）**

| 编号 | 维度 $n\times m$ | 非零元 nnz | 平均行长 | 行长 min / 中位 / max | CSR 工作集 `bytes_est` | 矩阵密度 (%) | 结构特征与主要考察点 |
|---|---|---:|---:|---|---:|---:|---|
| M1_small | 5,000 × 5,000 | 50,000 | 10.00 | 10 / 10 / 10 | 0.72 MB | 0.200000 | 小规模均匀随机；冒烟与正确性快检，数据可完全驻留 L3 |
| M2_rand10 | 300,000 × 300,000 | 3,000,000 | 10.00 | 10 / 10 / 10 | 43.20 MB | 0.003333 | 每行 10 个随机列；非规则间接访存、工作集超 L3，主带宽测试 |
| M3_band32 | 200,000 × 200,000 | 6,400,000 | 32.00 | 32 / 32 / 32 | 81.60 MB | 0.016000 | 列号取 $i,\dots,i+31 \bmod m$；行长整齐、局部性好，SIMD/展开/BCSR 友好 |
| M4_powerlaw | 100,000 × 100,000 | 1,995,513 | 19.96 | 1 / 13 / 542 | 26.35 MB | 0.019955 | 对数正态行长（设计均值 20、截断 $[1,2000]$）；重尾不均，检验按 nnz 切分与 ELL 填充惩罚 |
| M5_grid5pt | 490,000 × 490,000 | 2,447,200 | 4.99 | 3 / 5 / 5 | 41.13 MB | 0.001019 | 700×700 网格 5 点差分模板；结构化 PDE、局部性代表 |

说明：

- **工作集口径**：`bytes_est` 按与驱动一致的 CSR 流量公式 $12\,\text{nnz}+8(n+1)+8m+8n$ 估算（`val` 8 B + `colidx` 4 B 共 12 B/nnz，`rowptr`、`x`、`y` 各 8 B/元素）。M2、M3、M5 的工作集分别为 43.20、81.60、41.13 MB，均大于本机 30 MB L3；M4 为 26.35 MB，处于 L3 容量边缘；M1 仅 0.72 MB，全程缓存驻留。
- **“密度”与 `fill_ratio_pct` 的区分**：`manifest.json` 中的 `fill_ratio_pct` 是**矩阵密度** $100\cdot\text{nnz}/(nm)$；驱动输出中的 `fill_ratio_pct` 是 **L4 格式补零后的存储膨胀率** $100\cdot\text{stored}/\text{nnz}$。两者同名但含义不同，引用时须带上下文。
- **M4 的实现统计**：设计分布为对数正态（$\sigma=0.9$、$\mu=\ln 20-\sigma^2/2$，截断 $[1,2000]$），100,000 行实际得到 nnz = 1,995,513、行长为 1–542（中位数 13、均值 19.96），未触到 2000 上界。**因此 M4 的 ELL 没有触发驱动 1.2 亿槽位上限的 `error`，而是以 2716.1% 的填充率正常返回**（见 §5.1 与 §5.2），原计划中“M4 ELL 可能报 error”的情形在本次数据中未发生。
- **数据与代码来源（出处、版本、许可）**：上游 `jamtrott/spmvbench`（fork 基线 `a78323d`，GPL-3.0-or-later；本 fork 延续同一许可，上游原文件未修改算法）。测试矩阵全部由 `scripts/gen_matrix.py` 按种子 `20261224` 程序生成，**不使用任何第三方矩阵数据集**，无外部数据许可问题；生成脚本与 `manifest.json` 已随仓库提交。完整来源记录见资料仓库 `docs/data-sources.md`。

### 3.2 矩阵生成、校验与可复现性

生成命令（在核心仓库根目录执行）：

```bash
python scripts/gen_matrix.py --out ../spmvbench-docs/data --seed 20261224
```

- **随机流隔离**：每个矩阵使用独立种子 $\text{seed}_k=(\text{base\_seed}+1000003\cdot(k+1))\bmod 2^{31}$（$k=0,\dots,4$ 对应 M1–M5），其中列号抽样与取值分别使用 `seed_k` 与 `seed_k xor 0x9E3779B9` 两条流。因此 `--only M1` 单独生成的结果与全量生成逐字节一致，且重跑不依赖生成顺序或 Python 哈希随机化。
- **行列约束**：每行内列号严格升序、无重复；行号升序；同一 `(row,col)` 不重复；矩阵为 `%%MatrixMarket matrix coordinate real general`、1-based。M3/M5 的列号由确定性公式给出，M1/M2/M4 在 $[0,m)$ 内无放回抽样后排序。
- **文件头与维度行**：每个 `.mtx` 头部写入矩阵名、基础种子与矩阵种子、结构说明；维度行与 `manifest.json` 一致。
- **生成后自检**（`gen_matrix.py` 内置，任一失败即非零退出）：
  1. 文件头与维度行逐字段比对；
  2. 全量扫描条目，校验行号非降、同行列号严格递增、下标范围合法、条目总数等于声明 nnz（不是只数行数）；
  3. 用固定检查流抽 3 行复验列号无重复；本次抽样行（1-based）为：M1 `1906/2697/4895`、M2 `63479/121979/172607`、M3 `60990/86304/156612`、M4 `30495/43152/78306`、M5 `121979/172607/313223`，全部通过。
- **产物规模与耗时**：5 个 `.mtx` 共约 **304 MB**（十进制，约 290 MiB；M3 最大 140.1 MB），本机生成耗时 **35.5 s**（含自检）。`.mtx` 已被资料仓库 `.gitignore` 忽略、不入库；`manifest.json` 为每个矩阵记录 `name, n, m, nnz, bytes_est, min_row_len, median_row_len, max_row_len, fill_ratio_pct`，并附加 `file` 与 `sha256` 以便追溯。**本次在 Windows 笔记本上生成的 5 个 sha256 与角色 B 在 Linux 容器中生成的对应值逐个一致**，说明生成器跨平台可复现。

### 3.3 测量环境与工具链

本次 55 条测量与三张数据图在同一台机器、同一份驱动二进制、同一组 `.mtx` 上完成，环境快照见 `logs/env-a.md`，正式 run 记录见 `logs/bench-a.md`。关键参数如下：

**表 3-2　测量环境（数据来源：`logs/env-a.md`）**

| 项 | 配置 |
|---|---|
| 机型 / CPU | LENOVO 83DG，Intel Core i7-14650HX，**16 核 24 线程**（8 P 核 + 8 E 核，混合核） |
| 缓存 | L2 24 MB，L3 30 MB |
| 指令集 | 支持 AVX2 / FMA；**不支持 AVX-512**（SIMD 按 256 位、4×double 设计） |
| 内存 | 16 GB DDR5-5600 单条（Samsung），单通道理论 44.8 GB/s |
| 操作系统 | Windows 11 家庭版 中文版（build 26300） |
| 编译器 / 构建 | GCC 16.2.0（WinLibs MinGW-w64 UCRT）、GNU Make 4.4.1（`mingw32-make`） |
| Python / 绘图 | Python 3.13.14、matplotlib 3.11.2、numpy 2.5.5（`gen_matrix.py`/`bench.py` 仅用标准库） |
| 编译开关（按翻译单元隔离） | L0 `-O2`；L1 `-O3 -march=native -funroll-loops`；L2 `-O3 -march=native -mavx2 -mfma`；L3 `-O3 -march=native -funroll-loops -fopenmp`；ELL/SELL/BCSR `-O3 -march=native -funroll-loops`；驱动 `-O2` |
| 构建自检 | `test_kernels` PASS；`test_edge_cases` 24 checks / 0 failed；`bw_stream`、`cpu_peak` 自检 PASS；7 配置冒烟均 `status:"ok"` |
| 硬件计数器 | 本机无可用 `perf`（Windows 11 家庭版未接入性能计数器链路），未采 CPI / cache-misses，改用“实测 STREAM 带宽 + 实测 FMA 峰值”构造 Roofline |
| STREAM 实测（单线程，3×122 MiB） | Copy **25.226 GB/s**、Triad **21.398 GB/s**（理论单通道 44.8 GB/s 的 48%–56%） |
| FMA 峰值实测（`cpu_peak`） | 标量单线程 **17.7**、AVX2 单线程 **70.4**、AVX2 24 逻辑线程 **约 913.8 GFLOP/s**（多次区间 0.85–0.97 Tflops，std 7–11%）；16 线程 712 GFLOP/s |
| Roofline 拐点 | $P/B \approx 913/25.2 \approx 36$（乐观）～ $913/21.4 \approx 43$（Triad 保守）FLOP/byte |

补充说明：

- **`--batch 10` 计时协议（驱动 v0.3.0）**：Windows 笔记本存在后台进程与 P/E 混合核调频，单次调用级计时抖动大。驱动新增 `--batch N`：每个计时样本内连续执行 `N` 次核函数，`samples[r] = 样本墙钟 / N`，`median_ms`/`p95_ms` 仍表示**单次调用**耗时。正式 run 取 `--warmup 5 --repeat 30 --batch 10`，在保持“30 个正式样本、取中位数”口径不变的前提下摊薄调度抖动（噪声统计见 §3.5）。
- **Windows 构建**：核心仓库 Makefile 使用 `mingw32-make`；`spmv_driver.c` 的时间源与文件接口由 `win_compat.h` 适配。角色 B 的 Linux 验证环境需覆盖 `COMMON="-std=gnu11 -Wall -Wextra -Iinclude"` 才能编译（`logs/env-b.md`），仅属构建参数差异，不改变内核源码与优化开关。
- **混合核（8P+8E）是本环境的关键约束**：`--threads 8` 约对应 P 核规模，`--threads 16/24` 会把线程放到 P 核 SMT 兄弟或 E 核上；本实验未做绑核或线程亲和性控制，因此高线程结果反映的是“默认调度下的整机表现”，不能逐核归因（见 §5.3）。
- **STREAM 为单线程实现**：25.226 GB/s 是单线程可持续带宽；多线程下实测有效带宽可超过该值（M5 在 8 线程下 70.953 GB/s、M4 65.360 GB/s），因此 Roofline 图中“高于带宽屋顶”的点不违反物理约束，需结合多核聚合带宽与缓存复用解释（见 §5.1）。
- **角色 B 的 Linux 容器（`logs/env-b.md`）不进入正式数据**：其 5 vCPU、STREAM 41.7 GB/s、FMA 235 GFLOP/s 与本机差异过大，混用会破坏“同一台机器”的口径。该环境的价值在于：三个 Python 脚本在 Linux 上同样跑通、且 `gen_matrix.py` 产物 sha256 与 Windows 完全一致。

### 3.4 评测流程与测量口径

每个矩阵 11 次测量：L0、L1、L2 单线程；L3 取 1、2、4、8、16 线程（共 5 次）；L4 的 ELL、SELL、BCSR 各一次单线程（驱动规定的单线程格式内核）。5 个矩阵 × 11 = **55 次测量**，全部由 `scripts/bench.py` 顺序调用：

```powershell
python scripts/bench.py --driver tools/spmv_driver.exe --data ..\spmvbench-docs\data ^
    --out ..\spmvbench-docs\results\raw.csv --warmup 5 --repeat 30 --batch 10
```

单次调用命令固定为：

```text
spmv_driver --mtx data/<name>.mtx --config <C> --threads <T> ^
            --warmup 5 --repeat 30 --batch 10 --id <name>
```

- **计时与汇总**：每次先预热 5 遍，再正式测 30 个样本（每个样本内连续 `batch=10` 次核函数调用，耗时除以 10）；驱动对 30 个样本取中位数 `median_ms`、P95 `p95_ms`、样本相对标准差 `std_rel_pct`，并输出 `bytes_moved`、`gflops`、`bw_gbs`、`max_rel_err`、`convert_ms`、`fill_ratio_pct`。`bench.py` 只做编排、解析单行 JSON 与落盘，不改任何测量值。
- **吞吐与带宽**：`gflops = 2*nnz / median_ms`（有效浮点运算，不随 L4 填充膨胀）；`bw_gbs = bytes_moved / median_ms`。CSR 的 `bytes_moved = 12*nnz + 8(n+1) + 8m + 8n`；ELL/SELL/BCSR 按补零后实际存储量计（见 §2.4 与核心仓库 `README.additions.md` §3）。
- **转换开销**：L4 的 `convert_ms` 是一次性 CSR→格式转换的墙钟时间，**不计入 `median_ms`**，`fill_ratio_pct = 100*stored/nnz`；CSR 配置的 `convert_ms` 恒为 0、`fill_ratio_pct` 恒为 100。转换仅测一次、未做重复统计。
- **加速比与汇总**：`summary.csv` 对每个 `(matrix_id, config, threads)` 记录 `speedup = median_ms(L0) / median_ms`（同一矩阵的 L0 单线程为分母）与 `time_s = median_ms * repeat / 1000`（按单次调用耗时乘以样本数估算，不含 `batch` 倍率）。正文所有加速比均可按此式从 `raw.csv` 复算。
- **原始文件格式**：`raw.csv` 首行为 `# timestamp=2026-12-26T07:42:10+00:00 driver=tools/spmv_driver.exe`，其后为 **19 列**：`matrix_id, config, threads, n, m, nnz, warmup, repeat, batch, bytes_moved, median_ms, p95_ms, std_rel_pct, gflops, bw_gbs, max_rel_err, convert_ms, fill_ratio_pct, status`。

### 3.5 正确性门禁、错误处理与稳定性

#### （1）正确性门禁与单元测试覆盖

- 驱动以同矩阵的 L0 输出为参考，`max_rel_err = max|y−y_ref| / max(1, max|y_ref|)`；本次 55 行的最大值为 **1.117e-15**（M4 的 L1/L3），全部远低于 $10^{-12}$ 门限；无任何 `status != "ok"` 行。`bench.py` 还把成功行的 nnz 与 `manifest.json` 对比（不一致会告警），本次无告警。
- **单元测试**：`tests/test_kernels` 覆盖 4×4 手算样例与 70×50 含空行/短行/长行/尾片/尾块的结构化矩阵；`tests/test_edge_cases` 覆盖 24 项边界检查（空矩阵、零 nnz、1×1、行长 0–20、极端负载偏斜、重复/乱序列、极端长宽比、部分块行列、SELL 尾片、ELL/SELL 填充上限返回 -2、非法 CSR 拒绝）；两者均纳入 `mingw32-make check`。

#### （2）错误处理

若某配置返回 `status:"error"`（如 ELL/SELL 补零超过 1.2 亿槽位上限），`bench.py` 仍写入一行：`n, m, nnz` 取自 manifest，数值列留空、`status=error`，并继续后续配置；绘图脚本把这些位置留空并标 `ERR`。本次没有这类行；M4 的 ELL 填充虽达 2716.1%，但存储槽位约 54.2 M（< 120 M 上限），因此正常完成。

#### （3）稳定性与噪声

在 `--batch 10` 与关闭后台重负载（测量前确认游戏等已退出）的条件下，55 行 `std_rel_pct` 统计如下：

- 中位数 **10.33%**；**27 行 ≤ 10%**，**41 行 ≤ 15%**，最大 **39.0%**（M5 `L3@8`）。
- 超过 15% 的 14 行：M1（L0 29.0%、L3@2 34.2%、L3@16 17.1%）、M2（L3@8 20.5%、L3@16 24.6%）、M4（L3@4 15.0%、L3@8 26.7%）、M5（L0 16.9%、L1 15.3%、L3@2 15.5%、L3@4 22.4%、L3@8 39.0%、L3@16 27.5%、SELL 15.2%）。
- **M1 抖动**：中位数耗时仅 0.012–0.056 ms，处于毫秒以下计时区间，绝对工作量仅 5 万 nnz，**只作冒烟与正确性验证，不参与主结论的数值比较**。
- **高线程抖动**：L3@8/16 的 `std_rel_pct` 普遍偏高，来源是 Win11 后台调度、P/E 混合核与功耗管理；同一配置的 `median_ms` 在正式 run 中仍保持与低线程点一致的排序（见 `fig_scaling.png`）。此前 `batch=1` 试测时曾出现 55 行中仅 7–9 行 `std_rel_pct ≤ 10%`，该批数据已作废，不作为任何结论依据。

因此正文一律以中位数为主，并对 M1 与高线程的细粒度差值保持克制；不使用单次最小值或均值替代中位数；未采用锁频或绑核。

### 3.6 配置矩阵与数据覆盖

**表 3-3　每矩阵的 11 个测量点（全部为 ok）**

| 配置 | 线程数 | 内核文件 / 优化要点 | 传入 `--threads` |
|---|---|---|---|
| L0 | 1 | `src/csr_baseline.c`，`-O2` 标量 CSR，固定基线 | 1 |
| L1 | 1 | `src/spmv_l1.c`，`-O3 -march=native`、restrict、4 路累加器展开 | 1 |
| L2 | 1 | `src/spmv_l2.c`，AVX2 gather + FMA（8 元素展开、2 累加器） | 1 |
| L3 | 1 / 2 / 4 / 8 / 16 | `src/spmv_l3.c`，OpenMP，按 nnz 前缀和在 `rowptr` 上二分切分 | 1 / 2 / 4 / 8 / 16 |
| ELL | 1 | `src/format_ell.c`，补零到全局最长行，`[slot][row]` 列主序 | 1 |
| SELL | 1 | `src/format_sell.c`，每 32 行分片、片内补零，`[slice][slot][c]` | 1 |
| BCSR | 1 | `src/format_bcsr.c`，4×4 稠密块 CSR，块内列主序 | 1 |

全部 5 个矩阵均跑满上述 11 个配置（无缺测、无 error），共 55 行；`raw.csv` 与 `summary.csv` 行数一致（55 条数据行），满足“每个 `(matrix_id, config, threads)` 唯一”的约束。

### 3.7 仓库接口与产物清单

**表 3-4　核心仓库与资料仓库的产物与生成命令**

| 产物 | 生成命令 | 归属 / 是否入库 |
|---|---|---|
| `data/M1–M5.mtx`（约 304 MB） | `python scripts/gen_matrix.py --out ../spmvbench-docs/data --seed 20261224` | 资料仓库，`.gitignore` 忽略，不入库；可重建 |
| `data/manifest.json` | 同上 | 资料仓库，入库 |
| `results/raw.csv`、`results/summary.csv` | `python scripts/bench.py --driver tools/spmv_driver.exe --data ../spmvbench-docs/data --out ../spmvbench-docs/results/raw.csv --warmup 5 --repeat 30 --batch 10` | 资料仓库，入库 |
| `figures/fig_speedup.png`、`fig_scaling.png`、`fig_roofline.png` | `python scripts/plot_results.py --raw ../spmvbench-docs/results/raw.csv --out ../spmvbench-docs/figures --stream-gbs 25.226 --peak-gflops 913.8` | 资料仓库，入库 |
| `figures/fig_system.png`（结构图，非测量数据图） | 由 `figures/make_system_fig.py` 生成（不依赖 `raw.csv`） | 资料仓库，入库 |
| `scripts/gen_matrix.py`、`bench.py`、`plot_results.py` | — | 核心仓库 `scripts/`，入库 |

---

## 四、结果与分析

> 本章全部数值来自统一测量机正式数据（`logs/env-a.md`、`logs/bench-a.md`，协议 `--warmup 5 --repeat 30 --batch 10`）：`results/raw.csv` 共 55 行、55 ok / 0 error，最大相对误差 1.117e-15。每格可按 `matrix_id + config + threads` 回查；组织上先给数据表，再给图，最后分析原因。

### 4.1 指标口径

- 单配置耗时 $t_X$：取 `median_ms`（预热 5 次、正式 30 个样本；每个样本连续执行 `batch=10` 次核函数调用，耗时除以 10 折算为单次调用耗时）；同时报告 `p95_ms` 与 `std_rel_pct` 作为稳定性判据。本次 55 行 `std_rel_pct` 中位数 10.33%，27 行 ≤10%、41 行 ≤15%，最大 39.0%；`std_rel_pct > 15%` 的 14 行已在 §3.5 列出并说明原因，正文以中位数为主。
- 相对 L0 加速比：$S_X = t_{L0}/t_X$，L0 为同矩阵、同输入、`-O2` 单线程标量基线。
- 有效带宽：$BW_X = \text{bytes\_moved}_X / (t_X\cdot10^{-3}) / 10^9$（GB/s）；`bytes_moved` 口径见 §2.4 与核心仓库 `README.additions.md` 第 3 节。
- 带宽达成率：$\eta_X = BW_X / 25.226$（以实测 STREAM Copy 为单线程上限；Triad 21.398 GB/s 作为保守参考）。**$\eta_X > 1$ 的两类合法情形**：① M1（0.72 MB 工作集驻留 L3）与 L4 格式中 `bytes_moved` 低于 CSR 的场景；② L3 多线程的聚合带宽（多核同时取数可超过单线程 STREAM）以及 M3/M5 上 `x` 的跨行复用（模型只把 `x` 计一次）。报告不把 $\eta > 1$ 解读为突破物理带宽。
- 格式摊销盈亏点（L4 对比单线程 CSR）：若 $t_{fmt} < t_{L1}$，迭代场景下摊平转换成本的最小次数 $k^* = \lceil t_{convert}/(t_{L1}-t_{fmt}) \rceil$；若 $t_{fmt} \ge t_{L1}$，记 $k^* = \infty$（该格式相对单线程 CSR 无收益，只能与 L0 比）。对照基准固定为 **L1 单线程**（同为单线程、同 `-O3 -march=native` 优化等级），避免拿 L0 的 `-O2` 放大格式收益。

### 4.2 总加速比（相对 L0）

**表 4-1　各配置相对同矩阵 L0（单线程）的加速比（单线程配置与 L3@16T）**

| 矩阵 | L1 | L2 | L3@16T | ELL | SELL-C | BCSR |
|---|---|---|---|---|---|---|
| M1_small | 1.785 | 1.942 | 0.520 | 2.376 | 1.873 | 0.146 |
| M2_rand10 | 1.099 | 1.161 | 3.973 | 1.571 | 1.177 | 0.137 |
| M3_band32 | 0.985 | 1.097 | 1.805 | 0.813 | 1.143 | 1.089 |
| M4_powerlaw | 0.768 | 0.940 | 3.563 | 0.052 | 0.280 | 0.100 |
| M5_grid5pt | 0.956 | 0.845 | 2.650 | 0.898 | 1.154 | 0.371 |

表注：① M1 工作集约 0.72 MB，可驻留 L3，其“有效带宽”可高于单线程主存带宽（如 ELL 55.24 GB/s），**仅作冒烟与正确性，不用于宣称超过 STREAM 上限**；主结论用 M2–M5。② 本次 55 行全部 `status:"ok"`、最大相对误差 1.117e-15，无失效行；上表每格原始样本数 30（× `batch=10`），`L3@16T` 为 L3 在 16 线程下的点（L3 的线程扫描与峰值在 §4.3）。③ 单线程 L1/L2 在 M2–M5 上的平均加速比分别为 0.95× 与 1.01×（含 M1 为 1.12× 与 1.20×），收益有限且随结构变化；L4 三种格式中仅 M2 ELL（1.571×）、M5/M3 SELL（1.154×/1.143×）、M3 BCSR（1.089×）高于 1，其余为负优化。

![图 4-1　各矩阵下 L1、L2、ELL、SELL、BCSR 与 L3@16T 相对 L0 的加速比](../figures/fig_speedup.png)

**图 4-1　各配置相对 L0 的加速比（虚线为 1.0× 基线；柱顶数字为加速比值；无 error 行）**。可见单线程各配置大多在 1.0× 附近或以下（M2 的 ELL 1.57×、M4 的 ELL 0.05× 是两个极端），真正拉开差距的是多线程：L3@16T 在 M2/M4 上仍有 3.97×/3.56×，在 M5 为 2.65×、M3 为 1.81×、M1 为 0.52×。

**分析**：总加速比呈现明显分层。① 多线程 L3 是主收益来源（M2–M5 的 L3@16T 为 1.805–3.973×，峰值在 8 线程，见 §4.3）。② 单线程 L1/L2 收益有限：L1 只在 M2 为 1.099×（带宽由 L0 的 9.530 升到 10.469 GB/s），M3/M5 略低于 1、M4 仅 0.768×；L2 在 M2/M3 为 1.161×/1.097×，M4/M5 为 0.940×/0.845×。这是 SpMV 深度带宽受限（$AI\approx0.15$ 远低于拐点 36–43 flop/byte）且 `x[colidx[k]]` 为间接访存的直接结果：4 路展开与 AVX2 gather 只能在有限程度上改善 ILP/指令数，无法消除随机间接访问的代价（机制见 §4.6、§4.7）。③ L4 格式高度依赖结构：M2 ELL（填充 100.0%）最高，M4 的三种格式全为负优化（ELL 0.052×、BCSR 0.100×、SELL 0.280×），对照 §4.4 的填充率与带宽数据可定量说明（“格式的 $\eta$ 增益必须超过填充倍数”）。④ M1 仅作冒烟参考，其数值波动大，不参与结论。

### 4.3 线程扩展（L3，OpenMP 按 nnz 前缀和切分）

代表性矩阵 M2（非规则随机，L2 驻留差）与 M4（重尾）展开全部线程点；其余矩阵的关键点：M3 为 0.939 / 1.552 / 1.775 / 1.826 / 1.805（T=1/2/4/8/16），M5 为 0.982 / 1.558 / 1.946 / 3.331 / 2.650，M1 为 1.826 / 1.255 / 1.217 / 1.022 / 0.520（M1 仅冒烟）。M2–M5 的峰值均出现在 **T=8**。

**表 4-2　L3 线程扩展（M2 与 M4 全部线程点；S_T 相对同矩阵 L0 单线程）**

| 矩阵 | T | median_ms | S_T（相对 L0） | 有效带宽 GB/s | 达成率 $\eta$ | 并行效率 $S_T/T$ |
|---|---|---:|---:|---:|---:|---:|
| M2_rand10 | 1 | 4.138685 | 1.095 | 10.438 | 0.414 | 1.095 |
| M2_rand10 | 2 | 2.350010 | 1.929 | 18.383 | 0.729 | 0.964 |
| M2_rand10 | 4 | 1.525075 | 2.972 | 28.326 | 1.123 | 0.743 |
| M2_rand10 | 8 | 1.043580 | 4.344 | 41.396 | 1.641 | 0.543 |
| M2_rand10 | 16 | 1.140855 | 3.973 | 37.866 | 1.501 | 0.248 |
| M4_powerlaw | 1 | 2.307010 | 0.825 | 11.420 | 0.453 | 0.825 |
| M4_powerlaw | 2 | 1.161505 | 1.639 | 22.683 | 0.899 | 0.820 |
| M4_powerlaw | 4 | 0.705295 | 2.700 | 37.355 | 1.481 | 0.675 |
| M4_powerlaw | 8 | 0.403095 | 4.724 | 65.360 | 2.591 | 0.590 |
| M4_powerlaw | 16 | 0.534385 | 3.563 | 49.302 | 1.954 | 0.223 |

（L3@1 相对 L0 为 0.825–1.095×，反映单线程 OpenMP 路径的额外开销与编译参数差异，不是并行收益；并行扩展应看同一 L3 内核下 T≥2 相对 T=1 的变化。）

![图 4-2　L3 线程扩展：加速比（左轴，实线）与有效带宽（右轴，点线）随线程数变化](../figures/fig_scaling.png)

**图 4-2　L3 线程扩展（加速比与有效带宽随线程数 1/2/4/8/16 变化；黑虚线为理想线性 $S=T$）**。M2–M5 的加速比与带宽均在 **8 线程**达到峰值（M2 4.34×/41.4 GB/s、M3 1.83×/33.0 GB/s、M4 4.72×/65.4 GB/s、M5 3.33×/71.0 GB/s），16 线程全部回落（M2 3.97×、M3 1.81×、M4 3.56×、M5 2.65×）；M1 从 1 线程即开始下降（0.72 MB 工作量过小，线程开销占主导）。

**分析**：① 四个主矩阵（M2–M5）的加速比与带宽峰值一致出现在 **8 线程**，数值与 8P 核规模相符；16 线程较 8 线程全面回落（M2 −8.5%、M3 −1.1%、M4 −24.6%、M5 −20.4%，按加速比计），与 16C24T 混合核在默认调度下把线程分散到 E 核/P 核 SMT 兄弟、以及单通道带宽接近饱和的解释一致。② M4 从 T=1 的 0.825× 提升到 T=8 的 4.724×（×5.7），且 2 线程即达到 1.639×，说明按 nnz 前缀和二分切分有效平衡了重尾行长（行长 1–542、均值 19.96）；M4 在 T=8 的有效带宽 65.360 GB/s 为全表最高（M5 为 70.953 GB/s）。③ 并行效率 $S_T/T$ 在 8 线程为 0.543（M2）/0.228（M3）/0.590（M4）/0.416（M5）；M3 的绝对加速最低（1.826×），与其单线程 L0 基线已较高（18.097 GB/s）、工作集最大（81.60 MB，超出 30 MB L3）有关。④ 由于未做绑核，不能把 16 线程回落唯一归因于“E 核拖慢”或“带宽饱和”中的某一项（见 §5.3）。

### 4.4 存储格式对比（L4，单线程）

**表 4-3　L4 三种格式的填充率、转换耗时、耗时与相对 L0/L1 的加速比（单线程）**

| 矩阵 | 格式 | 填充率 % | convert_ms | median_ms | 相对 L0 | 相对 L1 | 有效带宽 GB/s | 达成率 $\eta$ | 盈亏点 $k^*$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M2_rand10 | ELL | 100.0 | 9.976 | 2.884845 | 1.571 | 1.430 | 14.143 | 0.561 | 9 |
| M2_rand10 | SELL | 100.0 | 8.897 | 3.850340 | 1.177 | 1.072 | 10.616 | 0.421 | 33 |
| M2_rand10 | BCSR | 1599.6 | 366.817 | 33.118185 | 0.137 | 0.125 | 12.117 | 0.480 | ∞ |
| M3_band32 | ELL | 100.0 | 16.624 | 5.547755 | 0.813 | 0.825 | 14.420 | 0.572 | ∞ |
| M3_band32 | SELL | 100.0 | 18.383 | 3.943335 | 1.143 | 1.161 | 20.300 | 0.805 | 30 |
| M3_band32 | BCSR | 112.5 | 225.252 | 4.138525 | 1.089 | 1.106 | 15.223 | 0.604 | 515 |
| M4_powerlaw | ELL | 2716.1 | 61.920 | 36.622150 | 0.052 | 0.068 | 17.803 | 0.706 | ∞ |
| M4_powerlaw | SELL | 473.1 | 18.957 | 6.803450 | 0.280 | 0.364 | 16.891 | 0.670 | ∞ |
| M4_powerlaw | BCSR | 1597.0 | 185.835 | 18.956355 | 0.100 | 0.131 | 13.964 | 0.554 | ∞ |
| M5_grid5pt | ELL | 100.1 | 8.601 | 2.149190 | 0.898 | 0.940 | 17.327 | 0.687 | ∞ |
| M5_grid5pt | SELL | 100.1 | 7.343 | 1.673485 | 1.154 | 1.207 | 22.317 | 0.885 | 22 |
| M5_grid5pt | BCSR | 399.3 | 90.446 | 5.209025 | 0.371 | 0.388 | 17.170 | 0.681 | ∞ |

（M1 仅冒烟，未列入主表：ELL 2.376×、SELL 1.873×、BCSR 0.146×，填充率 100.0% / 100.5% / 1577.4%，转换 0.144 / 0.178 / 4.273 ms，$k^*$=36 / 232 / ∞。`convert_ms` 为单次转换墙钟时间，不计入 `median_ms`；`fill_ratio_pct` 为 L4 补零存储膨胀率。）

**分析**：① **ELL** 在行长均匀且填充 100% 的 M2 上取得全部单线程配置最高的 1.571×（有效带宽 14.143 GB/s，较 L0 的 9.530 高 48%）：列主序 `[slot][row]` 让同 slot 连续、可沿行向量化（gather+FMA）；但 M4 因全局最长行 542 使填充达 2716.1%、流量从 26.35 MB 放大到 652.00 MB（24.7×），即使内核有效带宽由 13.837 升到 17.803 GB/s（+29%），净效果仍只有 0.052×；M3/M5 填充约 100% 却因 gather 与 slot 开销慢于 L1（0.813×/0.898×）。② **SELL-C** 把全局最大行长惩罚降为片内最大值：M4 的填充由 2716.1% 降至 473.1%，耗时由 36.622 ms 降至 6.803 ms（相对 ELL ×5.4），但 473.1% 的填充仍使其为 0.280×；M2/M3/M5 上 SELL 为 1.177×/1.143×/1.154×，其中 M5 的 `bytes_moved` 从 CSR 的 41.13 MB 降至 37.35 MB（−9.2%），有效带宽由 21.30 升至 22.32 GB/s（+4.8%），两者叠加得到 1.154×（相对 L1 1.207×）。③ **BCSR** 只在块结构明显的 M3 上为正（1.089×，相对 L1 1.106×）：填充 112.5%，`bytes_moved` 从 81.60 MB 降至 63.00 MB（−22.8%）；若带宽与 L0 相同预期约 $81.6/63.0\approx1.30\times$，实际仅 1.089×，因 BCSR 有效带宽 15.223 GB/s 低于 L0 的 18.097 GB/s（−16%），且 ISA 核验（`logs/isa-a.md`）显示 BCSR 仅 128-bit SLP、无 FMA/gather。M5 五点模板每列分散在不同 4×4 块中，块密度不足，填充 399.3%，仅 0.371×；M2/M4 随机/重尾结构下填充约 16×（1599.6%/1597.0%），为 0.137×/0.100×。④ **摊销点 $k^*$**（对照同为单线程的 L1，仅当 $t_{fmt}<t_{L1}$ 有定义）：M2 ELL 约 9 次、M2 SELL 约 33 次；M3 SELL 约 30 次、BCSR 需 515 次；M5 SELL 约 22 次；其余因单次内核已慢于 L1 记 $k^*=\infty$。即：ELL/SELL 适合 M2/M3/M5 这类行长均匀、需反复迭代的求解场景；BCSR 的转换成本（M3 需 225.252 ms）只有超长迭代且块结构明显时才有意义。逐项归因与失效清单见 §4.7、§4.8。

### 4.5 Roofline 定位与数据完整性

- 坐标轴：横轴为有效算术强度 $AI = 2\,nnz / \text{bytes\_moved}$（有效浮点 / 实际搬运字节），纵轴为 $\text{Gflops} = 2\,nnz/(10^6\cdot t)$。
- 屋顶线取同机实测：内存斜线 Copy 25.226 GB/s 与 Triad 21.398 GB/s（`logs/stream-a.md`）；计算水平线 AVX2 单线程 70.4 Gflops、全 24 逻辑线程约 0.91 Tflops（`logs/peak-a.md`）；拐点约 36–43 flop/byte。
- 本次 55 个点的 $AI$ 范围为 **0.0061–0.2032 FLOP/byte**，实测吞吐 0.109–9.901 GFLOP/s（最高点 M4 L3@8），有效带宽 9.530–70.953 GB/s（最高点 M5 L3@8）。全部点位于拐点左侧 2–4 个数量级；即使 L4 的 ELL 在 M4 上把流量放大 24.7 倍、$AI$ 进一步左移，也不可能靠格式把点推向右上方。
- 单线程 M2–M5 的最高有效带宽为 22.317 GB/s（M5 SELL），低于 Copy 屋顶，符合“单线程内存受限”；55 点中高于 Copy 屋顶的 22 个点由 **8 个 M1 点（0.72 MB 驻留 L3）与 14 个 L3 多线程点**构成，后者来自多核聚合带宽与 `x` 的跨行复用（模型只计一次 `x`），见 §5.1 第 5 条与 §4.7 的 L3 行。
- CSR 各层（L0–L3）的 `bytes_moved` 相同，$AI \approx 0.15$（$n=m$、每行约 10 非零元时），差异只来自有效带宽达成率 $\eta_X$：$\text{GFLOP/s} = AI\cdot BW = 0.15\cdot \eta_X\cdot 25.226$，单线程带宽上限即约 $25.2\times0.15\approx3.8$ GFLOP/s，实测单线程 L0/L1/L2 的吞吐为 1.32–3.11 GFLOP/s（M1 缓存驻留除外），均未超过该上限。
- L4 各格式因填充使 `bytes_moved` 增大、有效 $AI$ 进一步下降（ELL/SELL/BCSR 在 M4 上 $AI$ 低至 0.0061 量级），因此格式的净收益只能来自 $\eta$ 的提升能否超过填充倍数，定量判据见 §4.7。
- 线程数不改变单次 SpMV 的 $AI$，L3 各点落在同一竖线上，只是 $\eta$ 随线程数上升至 8 线程峰值后回落——多核优化的是“把带宽吃满”，而不是“提高计算密度”。

![图 4-3　全部 55 个有效数据点的 Roofline 定位](../figures/fig_roofline.png)

**图 4-3　Roofline 定位（55 个 ok 配置的算术强度 $2\cdot\text{nnz}/\text{bytes\_moved}$ 与实测 GFLOP/s，双对数轴）**。黑实线为 25.226 GB/s 的 STREAM Copy 带宽屋顶，红虚线为 913.8 GFLOP/s 的 FMA 计算屋顶（拐点约 36 FLOP/byte，远在横轴右侧）。全部点位于拐点左侧 2–4 个数量级，说明 SpMV 在本机完全处于带宽受限区；M1 的点高于 DRAM 屋顶是因为其 0.72 MB 工作集全程驻留 L3，多线程 L3 点高于单线程 STREAM 屋顶是因为展示了多核聚合带宽（见 §5.1 第 5 条）。

**数据准入与交叉检验**：仅 `status:"ok"` 且 `max_rel_err <= 1e-12` 的行进入图表；本次全部 55 行通过（最大相对误差 1.117e-15）；图由 `results/raw.csv` 生成，`summary.csv` 提供相对 L0 的加速比复核。对高于 25.226 GB/s 斜线的 22 个点逐项核查——M1 的 8 点为工作集驻留 L3；14 个 L3 多线程点为 M2 L3@4/8/16、M3 L3@2/4/8/16、M4 L3@4/8/16、M5 L3@2/4/8/16（均超过单线程 STREAM 带宽），符合多核聚合带宽与 `x` 复用解释；未改口径、未剔除数据点。

### 4.6 归因证据链与微架构旁证

每条结论按四段式给出：**现象**（`raw.csv` 的 $S$、$BW$、$\eta$、`std_rel_pct`）→ **对照**（与哪一层/哪种格式/哪个矩阵比）→ **微架构机制** → **旁证**。旁证来源固定为三类，均可复现：

1. **指令级核验（`logs/isa-a.md`）**：`objdump -d` 统计各目标文件的 SIMD 指令构成：
   - L0：仅 `addsd`/`mulsd` 各 1 类，确认为纯标量基线；
   - L1 / L3：无 `vgather*`、无 256-bit 指令，仅 `vaddpd`/`vmulpd` 128-bit SLP（编译器把 4 路累加的加法做了 2×128-bit 打包），间接访存仍为逐元素标量加载；
   - L2：含 3 个 `vgatherdpd` + 3 个 `vfmadd231pd`，确认为真 AVX2 gather + FMA；
   - ELL / SELL：含 `vgatherdpd` + `vfmadd132pd`（256-bit），沿行方向向量化；
   - BCSR：仅 `vaddpd`/`vmulpd`（128-bit，无 FMA、无 gather）。原因：`-std=c11` 下 GCC 默认 `-ffp-contract=off`，自动向量化不会把乘加合并成 FMA，且该内核对 4 行累加的步长访问被 SLP 成本模型判为 128-bit 更划算。它只能靠“块内一次读 `x[col]` 服务 4 行 + 减少行内元数据寻址”获益，损失则来自 4×4 填充。
2. **内存带宽天花板**：STREAM 实测 Copy 25.226 / Triad 21.398 GB/s（`logs/stream-a.md`）。
3. **计算天花板**：FMA 微基准标量 17.7、AVX2 单线程 70.4 Gflops、24 线程约 0.91 Tflops，拐点约 36–43 flop/byte（`logs/peak-a.md`）。

### 4.7 逐层机制与实测判定

**表 4-4　各层预期机制、实测数据与判定（相对 L0；M2–M5 为主）**

| 层级 | 设计机制与预期 | 本次实测（S 相对 L0；M2–M5 为主） | 机制判定（含与预期差异） |
|---|---|---|---|
| L1 | `-O3 -march=native -funroll-loops` + `restrict` + 4 独立累加器提升 ILP；但汇编显示无 gather、主循环仍为标量间接加载，预期 $S_{L1}$ 仅小幅偏离 1 | M2 1.099、M3 0.985、M4 0.768、M5 0.956（M1 1.785）；相对 L0 的带宽 9.530→10.469（M2）、18.097→17.831（M3）、13.837→10.628（M4）、21.304→20.356（M5）GB/s | 仅在行长均匀的 M2 上有 +9.9% 正收益；M4/M5 回退，M4 最差（0.768×，带宽 −23%）。说明瓶颈在 `x[colidx[k]]` 的随机/间接访存，而不在加法依赖链；M4 行长重尾（中位 13、长尾 542）下 4 路展开的尾部收尾与分支开销、以及展开后代码体积对指令缓存/取指的压力，超过 ILP 收益；M4 的回归是本层最大负结果，已在 §5.1 记录 |
| L2 | AVX2 `vgatherdpd` 每 4 个 `double` 一条但由微码实现、吞吐低于连续加载；FMA 只减少加法指令，在 $AI\approx0.15$ 时无上限帮助；预期在随机访存上持平或回退 | M2 1.161、M3 1.097、M4 0.940、M5 0.845（M1 1.942）；对应有效带宽 11.067 / 19.849 / 13.005 / 18.000 GB/s | 相对 L1 在 M2/M3/M4 上略高（+5.7% / +11.3% / +22.4%），但相对 L0 仅 M2/M3 微正，M4/M5 仍 <1。`gather` 在 M3（带状、x 访问局部）收益最大（1.097 vs L1 0.985），在 M5 网格上反而最低（0.845 vs L1 0.956），与“x 访问范围与局部性决定 gather 代价”一致；M4 上 L2 虽远好于 L1（0.940 vs 0.768），仍不足以抵消编译/展开损失 |
| L3 | 按 nnz 前缀和切分使各线程 nnz 均衡（尤其 M4 重尾）；上限由单通道带宽与混合核（8P+8E）决定；预期 $S_T$ 远小于 $T$，带宽随线程上升后饱和 | M2 1/2/4/8/16 线程：1.095 / 1.929 / 2.972 / 4.344 / 3.973（带宽 10.44 / 18.38 / 28.33 / 41.40 / 37.87 GB/s）；M4：0.825 / 1.639 / 2.700 / 4.724 / 3.563（11.42 / 22.68 / 37.36 / 65.36 / 49.30）；M3 峰值 1.826@8，M5 峰值 3.331@8 | **峰值一致出现在 8 线程**（M2–M5 皆然）；M4 从 0.825 提升到 4.724（×5.7），说明按 nnz 前缀和切分有效平衡了重尾行长；16 线程较 8 线程回落 5%–25%（M2 −8.5%、M3 −1.1%、M4 −24.6%、M5 −20.4%，均按加速比），与 16C24T 混合核默认调度把线程分散到 E 核/SMT 兄弟及带宽接近饱和的解释一致；因未绑核，不能把回落唯一归因于其中一项（§5.3）。并行效率 $S_T/T$ 在 8 线程为 0.543（M2）/0.228（M3）/0.590（M4）/0.416（M5）；M3 的绝对加速最低（1.826×），与其单线程 L0 基线已较高（18.097 GB/s）、工作集最大（81.60 MB，超出 30 MB L3）有关 |
| L4 · ELL | 列主序 `[slot][row]` 让同 slot 的 `val`/`colidx` 连续、可 AVX2 gather+FMA 沿行向量化；填充 $=n\cdot\max\text{len}/nnz$；需要 $\eta_{fmt}/\eta_{L1} > \text{fill}$ 才有净收益 | M2 1.571（fill 100.0%，14.143 GB/s）；M3 0.813（100.0%，14.420）；M4 0.052（2716.1%，17.803）；M5 0.898（100.1%，17.327）；M1 2.376（100.0%，55.24，冒烟） | M2 取得全部单线程配置最高加速 1.571×（带宽相对 L0 9.530→14.143，+48%），证明列主序向量化在行长均匀随机矩阵上有效；M4 填充 24.7× 流量（26.35→652.00 MB），即使内核带宽 13.837→17.803（+29%），净效果 0.052×；M3/M5 即使填充 100%，内核本身慢于 L1（gather 与 slot 开销），为 0.813/0.898 |
| L4 · SELL-C | 每 32 行一片、片内按最长行补齐，把 ELL 的全局最大行长惩罚降为片内最大值；窄带/网格填充与 ELL 接近，重尾显著下降；分片指针压缩 `rowptr` | M2 1.177（fill 100.0%，10.616 GB/s，convert 8.897 ms）；M3 1.143（100.0%，20.300）；M4 0.280（473.1%，16.891）；M5 1.154（100.1%，22.317）；M1 1.873（100.5%，43.80） | 重尾 M4 的填充率从 ELL 的 2716.1% 降到 473.1%、耗时从 36.622 ms 降到 6.803 ms（相对 ELL ×5.4），验证了分片把全局最大行长惩罚局部化；但 473.1% 的填充仍使净效果为 0.280×。M3/M5 上 SELL 相对 L1 为 1.161/1.207，M5 的 `bytes_moved` 从 CSR 41.13 MB 降到 37.35 MB（−9.2%）是正收益来源之一 |
| L4 · BCSR | 4×4 稠密块复用 `x[col]`、减少块行内间接寻址；但填充 $=16\,n_{\text{blocks}}/\text{nnz}$ 随块密度急剧变化；随机稀疏几乎每非零独占一块 → 预期负优化 | M2 0.137（fill 1599.6%，12.117 GB/s，convert 366.817 ms）；M3 1.089（112.5%，15.223，convert 225.252 ms）；M4 0.100（1597.0%，13.964）；M5 0.371（399.3%，17.170）；M1 0.146（1577.4%，32.98） | 仅 M3 为正（1.089×）：填充 112.5%、`bytes_moved` 81.60→63.00 MB（−22.8%），方向符合“同带宽约 1.30×”的预期，但实际只有 1.089×，因 BCSR 有效带宽 15.223 低于 L0 的 18.097（−16%），且 ISA 核验显示 BCSR 仅 128-bit SLP、无 FMA/gather（`logs/isa-a.md`）；M2/M4 填充约 16×，M5 399.3%，全部严重负优化，随机/网格结构不适合 4×4 块 |

### 4.8 失效与负优化清单（按实测逐行确认）

**表 4-5　失效与负优化清单**

| 矩阵 × 配置 | 实测现象（`raw.csv`） | 原因归类 | 证据列 / 旁证 | 处理 |
|---|---|---|---|---|
| M2_rand10 × BCSR | 0.137×；fill 1599.6%，median 33.118 ms，convert 366.817 ms，`bytes_moved` 401.30 MB | 填充失控 + 转换极慢 | `fill_ratio_pct`、`convert_ms`、$\eta$=0.480 | 保留数据，作为“格式依赖稀疏结构”的失效案例；$k^*=\infty$ |
| M4_powerlaw × ELL | 0.052×；fill 2716.1%，median 36.622 ms，convert 61.920 ms，652.00 MB；**未触发 error** | 全局 max_len（542）支配，流量放大 24.7× | `fill_ratio_pct`、`median_ms`、`bytes_moved` | 正常返回、原样记录；用 SELL（473.1%，0.280×）对照，均负优化 |
| M4_powerlaw × SELL / BCSR | 0.280× / 0.100×；fill 473.1% / 1597.0%；median 6.803 / 18.956 ms | 重尾下片内最大行长仍大 / 块密度极低 | `fill_ratio_pct`、`convert_ms` | 保留数据；$k^*=\infty$ |
| M5_grid5pt × BCSR | 0.371×；fill 399.3%，median 5.209 ms，convert 90.446 ms | 5 点模板列分散在不同 4×4 块，块密度不足 + 无 FMA | `fill_ratio_pct`、ISA 核验 | 保留数据；$k^*=\infty$ |
| M3_band32 × ELL | 0.813×；fill 100.0%，median 5.548 ms，带宽 14.420 GB/s | 无填充惩罚，但列主序 gather/slot 开销使内核慢于 L1 | `median_ms`、$\eta$=0.572 | 保留数据；同一矩阵改用 SELL（1.143×）与 BCSR（1.089×）为正 |
| M2/M3/M5 × L2、M4 × L2 | M5 0.845×、M4 0.940×（相对 L0）；M2/M3 1.161×/1.097×（相对 L1 为 +5.7%/+11.3%） | SIMD gather 不总是有利：x 访问局部性差时 gather 微码开销抵消 FMA | $S_{L2}$ vs $S_{L1}$、`logs/isa-a.md`、$\eta$ | 如实记录，不因“SIMD 应该更快”删点 |
| M1 × L3@8/16、M1 × L4 | M1 仅 5 万 nnz：L3@8 1.022×、L3@16 0.520×；L4 波动大（BCSR 0.146×） | 工作量过小、线程开销与计时分辨率主导 | `median_ms`（0.012–0.056 ms） | 只作冒烟与正确性，不参与主结论 |
| L3 高线程数 | 所有 M2–M5 的 L3@16 低于 L3@8（3.973 vs 4.344、1.805 vs 1.826、3.563 vs 4.724、2.650 vs 3.331）；`std_rel_pct` 15%–39% | 16C24T 混合核默认调度 + 带宽饱和（未绑核，不能唯一归因） | $\eta$ 随 T、$S_T/T$、`std_rel_pct` | 推荐线程数：本机取 **8**（在 8 线程同时取得加速比与有效带宽峰值） |

---

## 五、结论

### 5.1 主要结论

以下结论全部限定在 `logs/env-a.md` 的 i7-14650HX 笔记本环境与 M1–M5 上，数值来自 `results/raw.csv` / `summary.csv`；M1 仅作冒烟与正确性参考，主结论以 M2–M5 为准。

1. **多线程是本次最稳定的正收益来源，拐点在 8 线程；16 线程相对 8 线程全面回落。** L3@8 相对 L0 的加速比为 M2 4.344×、M3 1.826×、M4 4.724×、M5 3.331×（M1 1.022×，仅冒烟），四个主矩阵均值约 3.56×；L3@4 为 2.972/1.775/2.700/1.946×；L3@16 回落到 3.973/1.805/3.563/2.650×（M1 0.520×）。8 线程的有效带宽为 M2 41.396、M3 33.040、M4 65.360、M5 70.953 GB/s，已经是单线程 STREAM Copy（25.226 GB/s）的 1.3–2.8 倍——多核把可用带宽吃了上去。继续加到 16 线程后所有矩阵都低于 8 线程，与 16C24T 混合核（8P+8E）在默认调度下把线程分散到 E 核 / P 核 SMT 兄弟、以及共享内存带宽接近饱和一致；由于未绑核，无法进一步区分“核间不均”与“带宽饱和”的占比（见 §5.3）。
2. **单线程 L1/L2 收益有限且高度依赖矩阵结构。** L1 相对 L0：M2 1.099×、M3 0.985×、M4 0.768×、M5 0.956×（M1 1.785×）；L2：M2 1.161×、M3 1.097×、M4 0.940×、M5 0.845×（M1 1.942×）。M2–M5 上 L1 均值约 0.95×、L2 均值约 1.01×，仅 M2（随机 10 非零/行）与 M3（带状 32 非零/行）有小幅正收益；M4/M5 上 L2 反而低于 L1，说明 AVX2 `gather` 在 4 元组收集上本身的微码开销与 x 访问局部性不足抵消了 FMA 的收益。55 个点的有效算术强度只有 0.0061–0.2032 FLOP/byte，比本机 Roofline 拐点 36–43 FLOP/byte 低 2–4 个数量级，单线程内核无论怎么改都很难突破带宽天花板。
3. **L4 格式的收益完全取决于结构，填充率与转换开销是两个硬约束。** 单线程下表现最好的格式点：M2 的 ELL 1.571×（填充 100.0%，转换 9.976 ms）；M3 的 SELL 1.143×、BCSR 1.089×；M5 的 SELL 1.154×（填充 100.1%，转换 7.343 ms）。相反，M4 的 ELL 填充率 2716.1%、中位耗时 36.622 ms（仅 0.052×），SELL 把全局最大行长惩罚降为片内最大行长（填充 473.1%、114.91 MB），但仍只有 0.280×；M2 的 BCSR 填充 1599.6%、0.137×；M5 的 BCSR 填充 399.3%、0.371×；M3 的 ELL 填充 100.0%，但内核本身慢于 L1，只有 0.813×。
   - **BCSR 在 M3 上为正的机制**：4×4 稠密块只存块数据与块指针，没有逐非零的 `colidx`；M3 带状结构的块内密度足够高（填充仅 112.5%），使 `bytes_moved` 从 CSR 的 81.60 MB 降到 63.00 MB（−22.8%），按“同带宽则加速约 $81.6/63.0\approx1.30\times$”的预期方向正确；实测相对 L0 为 1.089×，低于 1.30×，原因是 BCSR 的有效带宽只有 15.223 GB/s（L0 18.097、L1 17.831 GB/s），且 ISA 核验显示 BCSR 仅 128-bit SLP、无 FMA、无 gather（`logs/isa-a.md`）。即“流量降了 22.8%”是正收益来源，“内核带宽效率也降了约 16%”抵消了一部分。
   - **ELL 在 M4 上失效的机制**：填充把流量从 26.35 MB 放大到 652.00 MB（24.7×），即使 ELL 内核的有效带宽从 L0 的 13.837 GB/s 提升到 17.803 GB/s（1.29×），净效果仍被填充惩罚压到 0.052×。这正是“布局收益必须超过填充倍数”的定量例证；SELL 把流量降到 114.91 MB（4.36×），仍不足以抵消，只回到 0.280×。
   - **M5 SELL 为正的机制**：填充仅 100.1%，且 SELL 的分片行指针把 CSR 的逐行 `rowptr`（490,001 项）压缩成约 1.5 万个分片指针，`bytes_moved` 从 41.13 MB 降到 37.35 MB（−9.2%）；有效带宽同时从 L0 的 21.304 提升到 22.317 GB/s（+4.8%），两者叠加得到 1.154×。M5 的 ELL 也是 100.1% 填充（37.24 MB），但中位耗时 2.149 ms（0.898×），说明 ELL 的 `[slot][row]` 布局在 5 点模板（短行、槽位少）上不如 SELL 的 32 行分片紧凑。
4. **格式转换必须按“重复迭代”摊销，单次调用几乎全部不划算。** 以同为单线程的 L1 为对照（$k^*=\lceil \text{convert\_ms}/(t_{L1}-t_{fmt})\rceil$，仅当 $t_{fmt}<t_{L1}$ 有定义）：M2 的 ELL 约 9 次迭代回本、SELL 约 33 次；M3 的 SELL 约 30 次、BCSR 需 515 次；M5 的 SELL 约 22 次；M1（仅参考）ELL 36 次、SELL 232 次。M3 的 ELL、M2 的 BCSR、M4 的全部三种格式、M5 的 ELL/BCSR 因单次内核已慢于 L1，$k^*$ 不存在。即：**ELL/SELL 适合 M2/M3/M5 这类行长均匀、需反复做 SpMV 的迭代求解场景（9–33 次迭代即可回本）；BCSR 的转换成本（M3 需 225 ms）使其只在超长迭代且块结构明显时才有意义。**
5. **Roofline 与实测带宽的一致性及“超屋顶”解释。** 55 个点的算术强度为 0.0061–0.2032 FLOP/byte，实测吞吐 0.109–9.901 GFLOP/s（最高点为 M4 L3@8），有效带宽 9.530–70.953 GB/s（最高点为 M5 L3@8）。对照单线程 STREAM Copy 25.226 GB/s：55 点中有 22 点在其上方，其中 8 点是 M1（0.72 MB 工作集全程驻留 L3，不作为主结论），另 14 点全部是 L3 多线程（M2/M3/M4/M5 的 L3@2/4/8/16 中满足带宽 > 25.226 GB/s 的点，M2 从 4 线程起、M3/M5 从 2 线程起、M4 从 4 线程起）。原因是 STREAM 基准为单线程，而 L3 是多核聚合带宽；同时 `bytes_moved` 把 `x` 只计一次，而 M3/M5 的带状/模板结构下 `x` 在行间高度复用、M4 工作集（26.35 MB）接近 L3 容量，实际 DRAM 流量低于模型计费字节。**单线程下 M2–M5 的最高有效带宽为 M5 SELL 的 22.317 GB/s，低于 Copy 屋顶，符合物理约束；超屋顶点应解读为“多核聚合 + 缓存复用”，不应当作突破 DRAM 带宽。**

### 5.2 进阶版完成情况与未达成目标的原因

- **基础版（L0–L3）**：全部完成——四个内核 + 驱动 + 单元测试/边界测试（`make check` 全部 PASS）+ 统一测量机 55 点正式数据 + 三张数据图 + ISA/STREAM/FMA 三类旁证；L1/L2 的预期收益有限与 M4 上 L1 回退均如实保留并给出机制解释（§4.7）。
- **进阶版（L4）**：ELL、SELL-C（分片 32 行）、BCSR（4×4 块）三种格式全部实现、测量并逐项归因；在结构匹配的矩阵上取得正收益（M2 ELL 1.571×、M3 SELL 1.143×、M3 BCSR 1.089×、M5 SELL 1.154×，且 M2 ELL、M3 SELL、M3 BCSR、M5 SELL 相对 L1 也为正），**但未达成“对所有矩阵通用加速”的目标**，原因有四点：① 填充率由矩阵结构决定（M4 ELL 2716.1%、M2 BCSR 1599.6%、M4 SELL 473.1%、M5 BCSR 399.3%），填充倍数超过布局带来的 $\eta$ 增益时必然负优化；② BCSR 编译产物只有 128-bit SLP、无 FMA/gather（`-std=c11` 下默认 `-ffp-contract=off`），且 M3 上有效带宽低于 L0 约 16%，使“流量 −22.8%”只兑现为 1.089× 而非约 1.30×；③ `convert_ms`（7.343–366.817 ms）对单次调用过重，只有 M2/M3/M5 的 ELL/SELL 等 9–33 次、M3 BCSR 515 次才回本；④ L4 只做单线程与单次转换，未做多线程格式内核与端到端迭代实测。
- **其余未达成项**：向上游 PR 仍为“无”（加分项，未列入主计划）；L3 的 16 线程回落只给出“混合核调度 + 带宽饱和”的联合解释，未做绑核对照；未取得硬件计数器指标（平台限制，以实测屋顶与汇编旁证替代）。

### 5.3 不足与下一步

1. **测量噪声尚未根治**：Windows 11 家庭版笔记本存在后台进程与 P/E 混合核，55 行中 27 行 `std_rel_pct ≤ 10%`、41 行 ≤ 15%，L3@8/16 行最高达 39.0%。已用 `--batch 10`（每样本 10 次调用取平均）与关闭后台重负载缓解并以中位数为主，但未锁频、未绑核，无法像 Linux `taskset`/`perf` 环境那样严格隔离；因此 M1 与高线程的细粒度差值只作趋势参考，不作为强结论。
2. **16 线程相对 8 线程回落的机制未完全证实**：现象是 M2–M5 的 L3@16 全部低于 L3@8（见 §5.1 第 1 条），既可能来自 8P+8E 混合核调度不均，也可能来自单通道 DDR5-5600 带宽饱和；本实验未做绑核、未关闭 E 核、未测每线程计时，不能把原因唯一归到其中一项。后续可用 `SetThreadAffinityMask` / `OMP_PROC_BIND` 做 P 核绑定对照。
3. **无 `perf` 硬件计数器**：Windows 11 家庭版未接入性能计数器链路（PAPI 亦未接入），未采 CPI、cache-misses、LLC-load-misses；只能用 STREAM 带宽 + FMA 峰值做实测屋顶，并以 `objdump` 汇编核验作旁证，缺少计数器层面的“为什么”。若后续环境可用 `perf stat`，应补 CPI/未命中率分析并入 §4。
4. **STREAM 只测了单线程**：25.226 GB/s 是单线程屋顶，Roofline 对多线程配置偏保守；多线程 L3 点高于单线程 STREAM 的解释依赖 `bytes_moved` 模型与 `x` 复用，未经计数器验证。后续可用多线程 `bw_stream` 或 `--threads` 扩展补一条“聚合带宽屋顶”。
5. **L3 只实现一种负载均衡策略**：按 nnz 前缀和二分切分，未单独实现“按行均分”与 static/dynamic 调度对照；对重尾矩阵均衡效果的论证以矩阵行长分布 + M4 的 0.825→4.724 扩展曲线为主，未虚构未测过的对照数据。
6. **L1 未手写软件预取**：GCC 自动预取对间接索引（`x[colidx[k]]` 地址依赖）无法生效，后续可在 L1/L2 对照中加入显式软件预取实验。
7. **L4 只测了单线程与单次转换**：`convert_ms` 仅测一次、未做重复统计，也未做“转换 + $k$ 次 SpMV”的端到端实测；$k^*$ 为公式推算的摊销点而非实测；多线程 ELL/SELL/BCSR 未做。
8. **M4 的 ELL 未触发 1.2 亿槽上限**：实际 max 行长 542、槽位约 54.2 M，故不存在 error 行，只有 2716.1% 填充的负优化；若希望展示“超限报错”的失效模式，需把 M4 的 $\sigma$ 或上界调大（会改变 manifest 与全部数据，需双方同意后统一重跑），本次不做。
9. **合成矩阵的边界**：未引入 SuiteSparse 真实矩阵，结论只对 M1–M5 这几类结构成立；真实应用矩阵的块结构、图结构可能落在两者之间，后续可补 1–2 个公开真实矩阵（附 DOI/许可/sha256）以增强外部效度。
10. **平台验证与正式数据分离**：`logs/env-b.md` 的 Linux 5 vCPU 数据仅用于验证脚本可移植性与生成结果一致性（5 个矩阵 sha256 与 Windows 完全一致），正式结论全部基于 `logs/env-a.md` 的 i7-14650HX 笔记本；两套绝对数值不可混用。

### 5.4 可复现命令与耗时

在核心仓库根目录（Windows PowerShell；需要 WinLibs `bin` 在 PATH 中，Linux 见 `logs/env-b.md` 的 `COMMON` 覆盖说明）：

```powershell
# 0) 构建与自检（约 10 s）
mingw32-make check

# 1) 生成 M1–M5 与 manifest（本机 35.5 s，产出约 304 MB .mtx，不入库）
python scripts\gen_matrix.py --out ..\spmvbench-docs\data --seed 20261224

# 2) 全网格测量（本机 108.8 s，55 测量 = 5 矩阵 × 11 配置，55 ok / 0 error）
python scripts\bench.py --driver tools\spmv_driver.exe ^
    --data ..\spmvbench-docs\data ^
    --out ..\spmvbench-docs\results\raw.csv ^
    --warmup 5 --repeat 30 --batch 10

# 3) 生成三张数据图（本机 2.7 s）
python scripts\plot_results.py --raw ..\spmvbench-docs\results\raw.csv ^
    --out ..\spmvbench-docs\figures ^
    --stream-gbs 25.226 --peak-gflops 913.8

# 4) 冒烟（可选，仅 M1/M4、repeat=5，写入临时路径以免覆盖正式 raw.csv）
python scripts\bench.py --driver tools\spmv_driver.exe --quick ^
    --out %TEMP%\raw_quick.csv
```

- **环境依赖**：Python ≥ 3.9（`gen_matrix.py`、`bench.py` 仅标准库；`plot_results.py` 需 `matplotlib` 与 `numpy`）；驱动需先由 `mingw32-make driver` 构建（`make check` 已包含）。
- **复现一致性**：同一平台与同一工具链下重跑，`manifest.json` 的 `sha256` 不变；`raw.csv` 的毫秒数会有机器噪声（尤其 M1 与高线程），但 `status`、`n, m, nnz`、`bytes_moved`、`fill_ratio_pct`、`max_rel_err` 应完全一致。
- **Roofline 参数来源**：`--stream-gbs 25.226` 来自 `logs/stream-a.md` 的 STREAM Copy 实测（单线程）；`--peak-gflops 913.8` 来自 `logs/peak-a.md` 的 `cpu_peak` 24 线程稳定值（区间 0.85–0.97 Tflops）。若改用其它机器的数据，这两个参数必须同步替换为该机实测值；若省略 `--stream-gbs`，脚本会退化为“取 L3@16T 最高实测带宽”作近似并在图例注明。

---

## 六、AI 使用说明

> 本节如实记录本课程设计中使用 AI 工具的环节、用途与验证方式。所有进入报告的数值均由脚本从 `results/raw.csv` / `manifest.json` 计算或生成，AI 不编造、不替代任何测量数据；全部提交内容经两位成员核对后以各自 GitHub 账号提交，最终由提交者负责。

### 6.1 使用 AI 的环节与用途

1. **环境搭建与问题排查**：在 Windows 11 上安装/配置 WinLibs MinGW-w64 GCC 16.2.0、`mingw32-make`、Python 3.13 与 `matplotlib`/`numpy`，排查 PATH、缺少 `libgomp-1.dll` 等运行时依赖，以及 Git 网络/认证配置等问题；AI 给出命令与排查思路，成员在本机执行并确认版本与结果。
2. **代码编写与调试**：AI 编程助手（WorkBuddy）辅助起草与调试 C 语言内核、测量驱动、测试与微基准（L0–L4 内核文件、`spmv_driver`、`test_kernels`、`test_edge_cases`、`bw_stream`、`cpu_peak`、`Makefile` 本地目标、`win_compat.h`）；在 Windows 定时抖动问题中辅助设计并实现驱动 v0.3.0 的 `--batch N` 选项，以及 `scripts/bench.py` 的 `--batch` 参数与 `plot_results.py` 的图注通用化修改。角色 B 独立编写了 `gen_matrix.py`、`bench.py`、`plot_results.py` 的初始版本；成员逐条阅读、编译并以测试确认后才提交。
3. **数据整理、统计与图表**：AI 辅助整理 `results/raw.csv` 的统计量（`std_rel_pct` 分布、Roofline 参数、盈亏点 $k^*$ 公式与计算）、核对表格回填以及生成图注文字；数值与图表均由脚本从 `raw.csv` 生成并经复算（见 6.2）。
4. **文档与报告撰写**：AI 辅助起草、合并与润色仓库 README、`docs/`、`logs/` 与报告第 1–6 节草稿；结构、结论与措辞由两人对照实测数据审定。
5. **未使用 AI 的部分**：正式测量是在统一测量机上由 `scripts/bench.py` 实际运行得到；测试矩阵由确定性程序生成；所有结论以 `raw.csv`、STREAM/FMA 微基准与 `objdump` 汇编核验为依据，不由 AI 生成或替代。

### 6.2 如何验证 AI 的产出

1. **构建与测试门禁**：`mingw32-make check` 全部通过——`test_kernels` PASS（4×4 手算样例与 70×50 含空行/短行/长行/尾片/尾块的结构化矩阵）、`test_edge_cases` 24 checks / 0 failed（空矩阵、零 nnz、1×1、极端行长、重复/乱序列、填充上限等）、`bw_stream` 与 `cpu_peak` 自检 PASS、7 个配置的驱动冒烟均为 `status:"ok"`。这直接验证了 AI 参与编写的 C 代码的正确性。
2. **独立复现与交叉核对**：`gen_matrix.py` 在角色 A 的 Windows 笔记本与角色 B 的 Linux 容器中分别生成的 5 个矩阵，`manifest.json` 中的 sha256 完全一致；55 行 `raw.csv` 的加速比、有效带宽、$k^*$ 与 `std_rel_pct` 统计均可由公式与脚本独立复算（`speedup = median_ms(L0)/median_ms`，`bw = bytes_moved/median_ms`），与报告表格逐项核对。
3. **汇编与微架构旁证**：用 `objdump -d` 核对 AI 关于“哪层用了 AVX2 gather/FMA、哪层只是 128-bit SLP、BCSR 无 FMA”的描述（`logs/isa-a.md`）；用自写 `bw_stream`、`cpu_peak` 实测值核对 Roofline 参数（`logs/stream-a.md`、`logs/peak-a.md`），不以 AI 描述代替硬件证据。
4. **实测纠偏的实例**：① 初始预期“M4 的 ELL 可能触发 1.2 亿槽位上限返回 error”被实测否定——实际 max 行长 542、槽位约 54.2 M，正常返回 2716.1% 填充，报告按实测改写；② 角色 B 在 Linux 5 vCPU 容器测得的数据与统一测量机差异过大，经比对后放弃作为正式数据，仅在 A 笔记本重跑 55 个点，并保留 `logs/env-b.md` 作为脚本可移植性验证；③ `batch=1` 试测时噪声过大（55 行仅 7–9 行 `std_rel_pct ≤ 10%`），随后改为 `--batch 10` 并整批重测（27 行 ≤10%、41 行 ≤15%，`std_rel_pct` 中位数 10.33%）。
5. **版本可追溯**：核心仓库与资料仓库的全部 commit 均保留在公开仓库中，可按提交号回溯每一项改动的作者与内容；本报告每个数值均可按 `matrix_id + config + threads` 回到 `raw.csv` 的对应行。

### 6.3 责任与限制说明

- AI 仅作为编程与文档辅助工具，不对实验设计取舍、数据取舍与结论负责；发现 AI 给出的解释与实测不符时，以实测与可复现脚本为准并改写报告。
- 本节经两位成员共同确认后提交；成员分工与提交历史详见核心仓库与资料仓库的 commit 记录。

---

*报告正文结束。配套材料：`results/raw.csv`、`results/summary.csv`、`data/manifest.json`、`figures/*.png`、`logs/*.md`（资料仓库）；内核、驱动、测试与脚本（核心仓库）。*
