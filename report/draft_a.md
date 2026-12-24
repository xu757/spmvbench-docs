# 项目报告草稿（角色 A 负责章节：第 1、2、4、5 节）

> 状态：第 1、2 节初稿 + 第 4、5 节分析骨架 v0.3（2026-12-25，已补 FMA 计算峰值、Roofline 拐点、指标口径、逐层归因与 ISA 旁证）。第 4、5 节数值待 M1–M5 实测数据回填；第 3、6 节由角色 B 撰写（见 `section3_6_draft.md`）。所有带【待实测】的数值一律在拿到 `results/raw.csv` 后替换，不保留任何预估值。

---

## 1 背景与选题

### 1.1 问题定义

稀疏矩阵向量乘（SpMV）计算 $y = Ax$，其中 $A\in\mathbb{R}^{n\times m}$ 绝大多数元素为零。工程上通常以压缩稀疏行（CSR）存储：

- `val[k]`：第 $k$ 个非零元的值（8 字节 `double`）；
- `colidx[k]`：其列号（4 字节 `int32`）；
- `rowptr[i] .. rowptr[i+1]-1`：第 $i$ 行非零元在 `val`/`colidx` 中的区间（`n+1` 个 8 字节下标）。

核心循环为 `for k in row i: sum += val[k] * x[colidx[k]]`，每非零元 2 次浮点运算、至少 12 字节元数据 + 2 次间接访存（读 `x[colidx[k]]`）。

### 1.2 为什么选它作为体系结构课程设计

1. **典型的访存受限（memory-bound）内核**：算术强度低，性能由存储层次、带宽与局部性决定，正好覆盖 Cache、SIMD、多核、Roofline 等核心知识点。
2. **优化空间清晰、可分层验证**：从编译参数/展开/预取（指令级并行）→ AVX2/FMA 向量化（SIMD + gather 代价）→ OpenMP 多核与负载均衡（Amdahl、混合核）→ 存储格式变换（ELL / SELL-C / BCSR，填充率与局部性权衡）。
3. **真实负载广泛**：共轭梯度等迭代法、图计算、PDE 离散、HPCG 等都以 SpMV 为热点；其“每元数据流量高 + 间接访存”的特征在体系结构课程中常作为反面/正面案例对照。
4. **实验可控**：上游 `jamtrott/spmvbench`（GPL-3.0）提供 Matrix Market 读取、CSR/ELL 与 OpenMP 基础设施，但 x86 侧没有显式 AVX2/FMA 内核；我方在 fork 上新增独立可控的内核与单行 JSON 测量入口，不改变上游程序，便于做严格消融。

### 1.3 实验目标与边界

- 目标：在同一台笔记本、同一工具链下，以固定 L0 标量 CSR 基线（`-O2`）为分母，逐层测出 L1–L4 的加速比、带宽利用率与扩展性，并用 Roofline 与实测数据解释每一层的收益与失效原因。
- 边界：单机 CPU 基础版（L0–L3）+ 存储格式进阶版（L4）；不做 GPU / 多机，不把“向上游提交 PR 并被合并”列为主计划（为可选加分项）。

---

## 2 体系结构分析与优化设计

### 2.1 Roofline 预期：SpMV 处于带宽受限区

按字节口径（详见 §2.4 与核心仓库 `README.additions.md`），CSR 的流量为

$$\text{bytes}=12\,\text{nnz}+8(n+1)+8m+8n,\qquad \text{flops}=2\,\text{nnz},\qquad AI=\frac{2\,\text{nnz}}{\text{bytes}}.$$

当 $n=m$ 且每行约 10 个非零元时，$AI\approx 2/(12+1.6)\approx0.15\ \text{flop/byte}$。本机 STREAM 实测持续带宽为 **Copy 25.2 GB/s / Triad 21.4 GB/s**（`logs/stream-a.md`，单通道 DDR5-5600 理论 44.8 GB/s）。据此：

- 算力天花板由同机 FMA 微基准实测（`tools/cpu_peak`，`logs/peak-a.md`）：标量单线程 **17.7 Gflops**、AVX2 单线程 **70.4 Gflops**（恰为 4 倍，说明单线程受同一 FMA 发射率限制）、AVX2 24 逻辑线程全开 **约 0.91 Tflops**（多次重复 0.85–0.97 Tflops，std 7–11%）；16 线程 0.71 Tflops。
- Ridge Point（计算峰值 / 实测带宽）= $913/25.2\approx36\ \text{flop/byte}$（乐观）～ $913/21.4\approx43\ \text{flop/byte}$（保守）；SpMV 的 $AI\approx0.15$ 比拐点低约 240 倍，**深处于带宽受限区，瓶颈在内存而非浮点单元**。
- 带宽受限区内的性能上限约为 $25.2\times0.15\approx3.8\ \text{Gflops}$（乐观）或 $21.4\times0.15\approx3.2\ \text{Gflops}$（Triad 保守），即有效带宽天花板决定了所有层级的加速比上限。

由此可见：任何减少实际流量、提高 Cache/行缓冲局部性、或把可用带宽吃满的优化才是主要收益来源；单纯提高浮点吞吐（更多 FMA）对带宽受限的 CSR 帮助有限。这一点也预示了 L2（AVX2 gather）在随机稀疏结构上可能收益有限，而 L3 多核与 L4 格式在特定结构上收益更明显——正式结论以第 4 节实测为准。

### 2.2 分层优化设计（每层一个独立编译单元/文件）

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
- **单一变量**：L1/L2 为单线程，L3 只加 OpenMP（不重复叠加其他新变量以外的技巧需在报告中说明）；L4 三种格式均为单线程内核，专门隔离“存储格式”的影响，CSR→格式转换耗时单独测记 `convert_ms`，不计入 `median_ms`。

### 2.3 L4 格式的流量与填充权衡

| 格式 | 存储量 `stored` | 流量口径 | 填充膨胀 |
|---|---|---|---|
| ELL | $n\cdot\max_i\text{len}(i)$ | $12\cdot\text{stored}+8m+8n$ | 受全局最长行支配；重尾矩阵可能极大 |
| SELL-C | $\sum_s \text{maxlen}_s\cdot C$ | $12\cdot\text{stored}+8(n_{\text{slices}}+1)+8m+8n$ | 仅受片内最长行支配，缓解重尾 |
| BCSR | $16\cdot n_{\text{blocks}}$ | $8\cdot\text{stored}+4n_{\text{blocks}}+8(nb_{\text{rows}}+1)+8m+8n$ | 取决于块内非零密度；随机矩阵上可能灾难性膨胀 |

保护措施：ELL/SELL 补零槽位上限 1.2 亿（约 1.44 GB），超限返回 `status:"error"` 而不耗尽内存；BCSR 在随机稀疏矩阵上的高填充预期会导致明显负优化，这一“失效案例”本身将作为报告归因分析的一部分（见第 5 节框架）。

### 2.4 测量方法与正确性门禁

- **输入**：Matrix Market `matrix coordinate real general`，1-based；向量 `x[j] = 1.0 + 0.001*(j % 977)` 由驱动生成，不落盘。
- **入口**：`tools/spmv_driver` 每次测一个「矩阵 × 配置 × 线程数」，输出一行 JSON（含 `median_ms, p95_ms, std_rel_pct, gflops, bw_gbs, max_rel_err, convert_ms, fill_ratio_pct, status` 等）。
- **计时**：预热 `warmup=5` 次、正式 `repeat=30` 次，取中位数为主指标、P95 与相对标准差用于稳定性判断；时间源 `CLOCK_MONOTONIC`。所有正式数据固定在角色 A 笔记本（i7-14650HX，16C24T，8P+8E，L2 24 MB / L3 30 MB，16 GB DDR5-5600 单通道，Win11，GCC 16.2.0）采集，详见 `logs/env-a.md`。
- **正确性门禁**：以 L0 输出为参考，$\text{max\_rel\_err}=\max_i|y_i-\text{ref}_i|/\max(1,\max_i|\text{ref}_i|)\le 10^{-12}$；不达标的数据不计入结论。
- **单元测试覆盖**：`tests/test_kernels` 覆盖 4×4 手算样例与 70×50 含空行/短行/长行/尾片/尾块的结构化矩阵；`tests/test_edge_cases` 覆盖 24 项边界检查（空矩阵、零 nnz、1×1、行长 0–20、极端负载偏斜、重复/乱序列、极端长宽比、部分块行列、SELL 尾片、ELL/SELL 填充上限返回 -2、非法 CSR 拒绝）；两者均纳入 `make check`。
- **图表与追踪**：`figures/` 三张图由 `scripts/plot_results.py` 从 `results/raw.csv` 生成；报告每个数字均可回溯到 `raw.csv` 的对应行。

### 2.5 评测矩阵（M1–M5，程序生成、种子 20261224）

| 名称 | 维度 | 每行非零 | 约 nnz | 结构特征 | 主要用途 |
|---|---|---|---|---|---|
| M1_small | 5,000×5,000 | 10 随机 | 5 万 | 小规模随机 | 冒烟与正确性快检 |
| M2_rand10 | 300,000×300,000 | 10 随机 | 300 万 | 工作集约 43 MB > L3 | 主带宽测试（非规则间接访存） |
| M3_band32 | 200,000×200,000 | 固定 32 带宽 | 640 万 | 行长整齐、局部性好 | SIMD / 展开 / 格式收益代表 |
| M4_powerlaw | 100,000×100,000 | 重尾（均值≈20，[1,2000]） | 约 200 万 | 行长严重不均 | 多核按 nnz 切分与 ELL 填充惩罚 |
| M5_grid5pt | 490,000（700×700 网格） | 5 点模板 | 约 245 万 | 结构化 PDE 局部性 | 真实科学计算场景代表 |

矩阵均由 `scripts/gen_matrix.py` 生成、无第三方数据许可问题；规格与统计见 `data/manifest.json`，来源说明见 `docs/data-sources.md`。

---

## 4 结果与数据分析

> 本节所有数值待 `results/raw.csv` / `summary.csv` 产出后回填；标记【待实测】的单元格不得估算填数。指标口径在数据产出前固定如下。

### 4.1 指标口径

- 单配置耗时 $t_X$：取 `median_ms`（预热 5 次、正式 30 次）；同时报告 `p95_ms` 与 `std_rel_pct` 作为稳定性判据，`std_rel_pct > 10\%` 的行需注明复测情况。
- 相对 L0 加速比：$S_X = t_{L0}/t_X$，L0 为同矩阵、同输入、`-O2` 单线程标量基线。
- 有效带宽：$BW_X = \text{bytes\_moved}_X / (t_X\cdot10^{-3}) / 10^9$（GB/s）；`bytes_moved` 口径见 §2.3 与核心仓库 `README.additions.md` 第 3 节。
- 带宽达成率：$\eta_X = BW_X / 25.226$（以实测 STREAM Copy 为上限；Triad 21.398 GB/s 作为保守参考），正常应 $\eta_X \le 1$。
- 格式摊销盈亏点（L4 对比单线程 CSR）：若 $t_{fmt} < t_{L1}$，迭代场景下摊平转换成本的最小次数 $k^* = \lceil t_{convert}/(t_{L1}-t_{fmt}) \rceil$；若 $t_{fmt} \ge t_{L1}$，记 $k^* = \infty$（该格式相对单线程 CSR 无收益，只能与 L0 比）。对照基准固定为 **L1 单线程**（同为单线程、同 `-O3 -march=native` 优化等级），避免拿 L0 的 `-O2` 放大格式收益。

### 4.2 总加速比（相对 L0）【待实测】

| 矩阵 | L1 | L2 | L3@16T | ELL | SELL-C | BCSR |
|---|---|---|---|---|---|---|
| M1_small | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M2_rand10 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M3_band32 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M4_powerlaw | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M5_grid5pt | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |

表注：① M1 工作集约 0.6 MB，可驻留 L2/L3，其“有效带宽”可高于主存带宽，**仅作冒烟与正确性，不用于宣称超过 STREAM 上限**；主结论用 M2–M5。② 任一格若 `status:"error"` 或 `max_rel_err > 1e-12`，填“失效（原因）”并在 §5.3 列出，不隐藏负结果。③ 每格原始样本数 30，`std_rel_pct` 超 10% 的格在附录给出复测记录。

### 4.3 线程扩展（L3，OpenMP 按 nnz 前缀和切分）【待实测】

代表性矩阵 M2（非规则随机，L2 驻留差）与 M4（重尾）展开全部线程点；其余矩阵在总结表给出 T=16。

| 矩阵 | T | median_ms | S_T（相对 L0） | 有效带宽 GB/s | 达成率 $\eta$ | 并行效率 $S_T/T$ |
|---|---|---|---|---|---|---|
| M2_rand10 | 1 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | — |
| M2_rand10 | 2 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M2_rand10 | 4 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M2_rand10 | 8 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M2_rand10 | 16 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M4_powerlaw | 1 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | — |
| M4_powerlaw | 2 / 4 / 8 / 16 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |

（正式表按 raw.csv 全量回填；另绘加速比—线程数与带宽—线程数双图。）

### 4.4 存储格式对比（L4，单线程）【待实测】

| 矩阵 | 格式 | 填充率 % | convert_ms | median_ms | 相对 L0 | 相对 L1 | 有效带宽 GB/s | 达成率 $\eta$ | 盈亏点 $k^*$ |
|---|---|---|---|---|---|---|---|---|---|
| M2_rand10 | ELL / SELL / BCSR | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M3_band32 | ELL / SELL / BCSR | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M4_powerlaw | ELL / SELL / BCSR | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |
| M5_grid5pt | ELL / SELL / BCSR | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 | 【待实测】 |

（M1 省略；每矩阵三行展开为一张 n×3 子表，正式稿以 raw.csv 为准。）

### 4.5 Roofline 定位（模型与实测天花板）

- 坐标轴：横轴为有效算术强度 $AI = 2\,nnz / \text{bytes\_moved}$（有效浮点 / 实际搬运字节），纵轴为 $\text{Gflops} = 2\,nnz/(10^6\cdot t)$。
- 屋顶线取同机实测：内存斜线 Copy 25.226 GB/s 与 Triad 21.398 GB/s（`logs/stream-a.md`）；计算水平线 AVX2 单线程 70.4 Gflops、全 24 逻辑线程约 0.91 Tflops（`logs/peak-a.md`）；拐点约 36–43 flop/byte。
- CSR 各层（L0–L3）的 `bytes_moved` 相同，$AI \approx 0.15$（$n=m$、每行约 10 非零元时），全部落在带宽斜线下方左侧的垂直窄带内；纵轴差异只来自实际带宽达成率 $\eta_X$ 的不同（$\text{Gflops} = AI\cdot BW = 0.15\cdot \eta_X\cdot 25.226$），带宽上限即 $0.15\times25.226\approx3.8$ Gflops。
- L4 各格式因填充使 `bytes_moved` 增大、有效 $AI$ 进一步下降（点向左移），因此格式不可能把点推向右上方；其净收益只能来自 $\eta$ 的提升能否超过填充倍数，定量判据见 §5.2。
- 线程数不改变单次 SpMV 的 $AI$，L3 各点也落在同一竖线上，只是 $\eta$ 随线程数上升/饱和——这直接说明多核优化的是“把带宽吃满”，而不是“提高计算密度”。

### 4.6 Roofline 图与数据完整性

- `figures/roofline.png`：叠全部有效数据点（M2–M5 × 配置）与两条带宽斜线、两条计算水平线；图注写明测量机与日期。
- 数据准入：仅 `status:"ok"` 且 `max_rel_err <= 1e-12` 的行进入图表；被剔除的行在 §5.3 说明原因。每张图的数据源为 `results/summary.csv`，可回溯到 `raw.csv` 的具体矩阵×配置×线程行。
- 交叉检验：任何位于 25.2 GB/s 斜线上方的点先查三项——计时是否含冷启动（预热不足）、`bytes_moved` 是否漏算（如格式的 `bcolidx`/padding 元数据）、矩阵工作集是否驻留缓存（M1、或 L2 能容纳的 x 访问范围）；不改口径直到找到原因。

---

## 5 优化归因与失效分析

### 5.1 证据链方法

每条结论按四段式给出：**现象**（`raw.csv` 的 $S$、$BW$、$\eta$、`std_rel_pct`）→ **对照**（与哪一层/哪种格式/哪个矩阵比）→ **微架构机制** → **旁证**。旁证来源固定为三类，均可复现：

1. **指令级核验（`logs/isa-a.md`）**：`objdump -d` 统计各目标文件的 SIMD 指令构成：
   - L0：仅 `addsd`/`mulsd` 各 1 类，确认为纯标量基线；
   - L1 / L3：无 `vgather*`、无 256-bit 指令，仅 `vaddpd`/`vmulpd` 128-bit SLP（编译器把 4 路累加的加法做了 2×128-bit 打包），间接访存仍为逐元素标量加载；
   - L2：含 3 个 `vgatherdpd` + 3 个 `vfmadd231pd`，确认为真 AVX2 gather + FMA；
   - ELL / SELL：含 `vgatherdpd` + `vfmadd132pd`（256-bit），沿行方向向量化；
   - BCSR：仅 `vaddpd`/`vmulpd`（128-bit，无 FMA、无 gather）。原因：`-std=c11` 下 GCC 默认 `-ffp-contract=off`，自动向量化不会把乘加合并成 FMA，且该内核对 4 行累加的步长访问被 SLP 成本模型判为 128-bit 更划算。它只能靠“块内一次读 `x[col]` 服务 4 行 + 减少行内元数据寻址”获益，损失则来自 4×4 填充。
2. **内存带宽天花板**：STREAM 实测 Copy 25.226 / Triad 21.398 GB/s（`logs/stream-a.md`）。
3. **计算天花板**：FMA 微基准标量 17.7、AVX2 单线程 70.4 Gflops、24 线程约 0.91 Tflops，拐点约 36–43 flop/byte（`logs/peak-a.md`）。

### 5.2 逐层机制与判定规则

| 层级 | 预期机制（正/负） | 判定证据（raw.csv） | 若与预期不符的解释方向 |
|---|---|---|---|
| L1 | `-O3 -march=native -funroll-loops` + `restrict` + 4 独立累加器：提升 ILP/隐藏加法延迟；但汇编显示无 gather、主循环仍是标量间接加载，且内存受限，预期 $S_{L1}$ 仅小幅 >1 | $S_{L1}$、`std_rel_pct`；M2（行长均匀 10）vs M4（长行多）对比 | 若 $S_{L1}\approx1$：瓶颈在每次 `x[colidx[k]]` 的指针追逐/LLC 缺失，不在加法链；M4 若略高：长行摊薄了行首开销、4 累加器对长行更有效 |
| L2 | AVX2 `vgatherdpd` 每 4 个 `double` 一条指令但在 Intel 上由微码实现、吞吐低于连续加载；FMA 只减少加法指令，对 $AI\approx0.15$ 无上限帮助。预期仅在列号局部性好（M3 带宽 32、x 命中 L1）时不劣，在 M2/M4 随机访问时可能持平或回退 | $S_{L2}$ 与 $S_{L1}$ 之差（同矩阵、同单线程）；对照 `gflops` 与 $\eta$ | 若 L2 优于 L1 明显：说明在 x 访问集中区 gather 仍减少循环控制与加载指令数；若回退：gather 微码开销 + x 访问范围大（M2 的 x 为 2.4 MB，超出 L1 但可驻留 L2，随机 gather 命中 L2 延迟高） |
| L3 | 按 nnz 前缀和切分使各线程 nnz 均衡（尤其 M4 重尾）；上限由单通道 25.2 GB/s 与混合核（8P+8E）决定：线程增多时 $\eta$ 升向 1 后饱和，Turbo 频率随活跃核数下降，E 核访存份额有限，SMT 共享 L1/L2；故 $S_T$ 远小于 $T$、并行效率随 $T$ 递减 | 线程点 1/2/4/8/16 的 $\eta$、$S_T$、$S_T/T$；M4 与 M2 的扩展曲线对比 | 若 M4 的 T=16 效率显著高于 M2：均衡切分 + 长行更利于流水；若 T=16 出现负扩展：超线程争用与调度开销超过带宽增益，需在报告中注明可用线程数（如推荐 8/16） |
| L4 · ELL | 列主序 `[slot][row]` 让同一 slot 的 `val`/`colidx` 连续、可用 AVX2 gather+FMA 沿行向量化；填充 $\text{fill}=n\cdot\max\text{len}/nnz$。收益条件（忽略 x/y 小项）：$S_{fmt}/S_{L1} \approx (\eta_{fmt}/\eta_{L1})/\text{fill}$，即需要达成率提升超过填充倍数 | `fill_ratio_pct`、`convert_ms`、$\eta$、$k^*$；M3/M5（行长齐）vs M4（重尾） | 若窄带矩阵仍无收益：$\eta$ 已接近 1 无可榨取；若重尾矩阵填充极大或触发 `error`（如 max_len 使 `n*max_len > 1.2e8`）：正是 ELL 的全局 max_len 缺陷，用 SELL 对照验证 |
| L4 · SELL-C | 每 32 行一片、片内按最长行补齐，把 ELL 的全局最大值惩罚降为片内最大值；窄带/网格矩阵与 ELL 填充接近，重尾矩阵填充显著低于 ELL；尾片不足 32 行用标量收尾，损失有界 | `fill_ratio_pct`、`median_ms`、$\eta$、`convert_ms`（转换一趟扫描 + 逐片统计） | 若 SELL 相比 ELL 只略好：说明行长在片内已较均匀（M3/M5）；若转换耗时占比高：摊销点 $k^*$ 给出迭代求解场景下的回本次数 |
| L4 · BCSR | 4×4 稠密块复用 `x[col]`、减少块行内间接寻址；但填充 $\text{stored}=16\,n_{\text{blocks}}$。随机稀疏矩阵（M2 每行 10 非零，块内期望非零约 $10\cdot4/300000\ll1$）几乎每非零独占一块 → 填充约十余倍，$\eta$ 不可能同倍提升 → 必然负优化；规则块结构（M5 五点网格/带状）块密度高时才有意义 | `fill_ratio_pct`、$\eta$、`convert_ms`；结合 `logs/isa-a.md` 的“无 FMA/无 gather”说明 | 若 BCSR 在 M5 仍负：网格 5 点每列分散在不同 4×4 块，块密度不足 + 仅 128-bit SLP；若某矩阵为正：报告其块密度与填充率，作为格式适用边界 |

### 5.3 失效与负优化清单（回填后逐行确认）

| 矩阵 × 配置 | 预期现象（待验证） | 原因归类 | 证据列/旁证 | 处理 |
|---|---|---|---|---|
| M2_rand10 × BCSR | 严重负优化：填充约 10–16 倍、转换耗时远超单次 SpMV | 填充失控 | `fill_ratio_pct`、`convert_ms`、$\eta$ | 保留数据，作为“格式依赖稀疏结构”的失效案例 |
| M4_powerlaw × ELL | 填充极大，可能触发 1.2 亿槽上限返回 `status:"error"` | 全局 max_len 支配 | `status`、`fill_ratio_pct` 或错误行日志 | 若 error 则原样记录并解释；改看 SELL-C 对照 |
| M2/M4 × L2 | 可能 ≤ L1（gather 微码代价 + x 随机访问） | SIMD 不总是有利 | $S_{L2}$ vs $S_{L1}$、`logs/isa-a.md` | 如实记录，不因“SIMD 应该更快”而删点 |
| L3 高线程数 | 并行效率递减/平台期 | 带宽饱和、混合核、Turbo | $\eta$ 随 T、$S_T/T$ | 给出推荐线程数（使 $\eta$ 接近 1 的最小 T） |

### 5.4 局限与未做事项

- L3 只实现按 nnz 前缀和切分一种负载均衡策略，未单独实现“按行均分”与 static/dynamic 调度对照；对重尾矩阵均衡效果的论证以矩阵行长分布 + 与 M2 的扩展对比为主，不虚构未测过的对照数据。
- Windows 11 家庭版无可用的 `perf`/硬件性能计数器采集链路（PAPI 亦未接入），因此不报告实测 CPI、LLC miss rate；以汇编核验、STREAM/峰值微基准与 Roofline 定位作为替代证据，报告口径中明确说明降级原因。
- L1 未手写软件预取；GCC 自动预取对间接索引无效（`x[colidx[k]]` 地址依赖），是否有效只能通过 L2/L4 的对照与汇编判断。
- 表格中所有【待实测】占位必须由 `results/raw.csv` 回填；若最终数据与 §5.2 预期相反，以数据为准改写机制解释，并记录“预期—实测”差异本身。

---

*草稿说明：本文件由角色 A 起草，第 3、6 节在 `section3_6_draft.md`（角色 B），最终合并进报告模板并导出 PDF。*