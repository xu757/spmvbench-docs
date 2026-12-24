# 项目报告草稿（角色 A 负责章节：第 1、2、4、5 节）

> 状态：第 1、2 节初稿 v0.2（2026-12-25 00:55，已补 FMA 计算峰值与 Roofline 拐点）。第 4、5 节待 M1–M5 实测数据回填；第 3、6 节由角色 B 撰写（见 `section3_6_draft.md`）。所有带【待实测】的数值一律在拿到 `results/raw.csv` 后替换，不保留任何预估值。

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
- **迭代求解正确性**：`tests/test_kernels` 覆盖 4×4 手算样例、70×50 含空行/短行/长行/尾片/尾块的结构化矩阵，确保 ELL / SELL / BCSR 边界条件正确。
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

## 4 结果与数据分析（待实测回填）

框架：4.1 总加速比表（M1–M5 × L1/L2/ELL/SELL/BCSR/L3@16T 相对 L0）；4.2 线程扩展（L3 1/2/4/8/16，加速比与带宽双图）；4.3 格式对比（fill_ratio、convert_ms、有效带宽）；4.4 Roofline 图（AI vs Gflops，叠实测 25.2 / 21.4 GB/s 带宽天花板与计算上限）。

【待实测】

## 5 优化归因与失效分析（待实测回填）

预设归因维度（以 `raw.csv` 为准逐条验证或推翻）：

1. L1 收益来源：`-O3` + 4 路累加器展开 → IPC/ILP 提升，预期小到中等；行长短（M2/M3）与行长长（M4）敏感度不同。
2. L2 gather：AVX2 的 `vgatherdpd` 吞吐低于连续加载，预期在 M3（列号有规律、Cache 命中高）收益较好，在 M2/M4 随机访存下可能仅小幅提升甚至回退；回退即记录为“SIMD 不总是有利”的实证。
3. L3：按 nnz 前缀和切分预期在 M4（重尾）明显优于按行均分；16T 受单通道带宽 25.2 GB/s 天花板限制，加速比远低于 16×，拐点出现在内存饱和处；8P+8E 混合核下 E 核与 P 核的吞吐差异需要讨论。
4. L4：M3/M5 等结构化矩阵填充低、局部性收益大；M2 随机矩阵 BCSR 填充率爆炸导致负优化；ELL 在 M4 可能因最长行超限返回 error 或填充极大；`convert_ms` 与单次 SpMV 时间同量级时，格式转换的一次性成本需单独讨论（迭代求解场景可摊薄）。
5. 失效与降级：任何 `status:"error"` 或 `max_rel_err>1e-12` 的行都列出原因与处理（跳过、降级、裁剪），不掩盖负结果。

【待实测】

---

*草稿说明：本文件由角色 A 起草，第 3、6 节在 `section3_6_draft.md`（角色 B），最终合并进报告模板并导出 PDF。*
