# 报告第 3、6 节（角色 B 初稿；按统一测量机正式数据回填 v2）

> 数据来源：`data/manifest.json`、`results/raw.csv`（55 行，55 ok / 0 error）、`results/summary.csv`、`figures/*.png`。
> 测量环境：`logs/env-a.md`（角色 A 笔记本，i7-14650HX 16C24T）与 `logs/bench-a.md`（正式 run 记录）。**本稿全部数值均在同一台统一测量机上测得**；角色 B 的 Linux 5 vCPU 容器（`logs/env-b.md`）仅作脚本可移植性与生成结果交叉核对（5 个矩阵 sha256 一致），不产生正式数据。
> 文中所有数值均可在 `raw.csv` 对应 `matrix_id + config + threads` 行核对；表格由脚本统计生成，未手工改数。测量协议为 `--warmup 5 --repeat 30 --batch 10`（驱动 v0.3.0）。

---

## 3 测试矩阵与评测方法

### 3.1 测试矩阵设计

测试集由 5 个合成矩阵 M1–M5 组成，覆盖“随机间接访存 / 规则带状 / 重尾不均 / 结构化 PDE 网格”四类典型稀疏结构，以及从小规模冒烟到超出 L3 容量的工作集。全部矩阵为方阵（$n=m$）、非对称、非零元取值 $U(0.5,2.0)$ 并保留 6 位小数，由核心仓库 `scripts/gen_matrix.py` 按固定种子生成；规格与统计见 `data/manifest.json`，本节表 3-1 即其摘要。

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
- **M4 的实现统计**：设计分布为对数正态（$\sigma=0.9$、$\mu=\ln 20-\sigma^2/2$，截断 $[1,2000]$），100,000 行实际得到 nnz = 1,995,513、行长为 1–542（中位数 13、均值 19.96），未触到 2000 上界。**因此 M4 的 ELL 没有触发驱动 1.2 亿槽位上限的 `error`，而是以 2716.1% 的填充率正常返回**（见 §6.1 与 §6.4），原计划中“M4 ELL 可能报 error”的情形在本次数据中未发生。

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

本次 55 条测量与三张图在同一台机器、同一份驱动二进制、同一组 `.mtx` 上完成，环境快照见 `logs/env-a.md`，正式 run 记录见 `logs/bench-a.md`。关键参数如下：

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

- **`--batch 10` 计时协议（驱动 v0.3.0）**：Windows 笔记本存在后台进程与 P/E 混合核调频，单次调用级计时抖动大。驱动新增 `--batch N`：每个计时样本内连续执行 `N` 次核函数，`samples[r] = 样本墙钟 / N`，`median_ms`/`p95_ms` 仍表示**单次调用**耗时。正式 run 取 `--warmup 5 --repeat 30 --batch 10`，在保持“30 个正式样本、取中位数”口径不变的前提下摊薄调度抖动（噪声统计见 §3.4）。
- **Windows 构建**：核心仓库 Makefile 使用 `mingw32-make`；`spmv_driver.c` 的时间源与文件接口由 `win_compat.h` 适配。角色 B 的 Linux 验证环境需覆盖 `COMMON="-std=gnu11 -Wall -Wextra -Iinclude"` 才能编译（`logs/env-b.md`），仅属构建参数差异，不改变内核源码与优化开关。
- **混合核（8P+8E）是本环境的关键约束**：`--threads 8` 约对应 P 核规模，`--threads 16/24` 会把线程放到 P 核 SMT 兄弟或 E 核上；本实验未做绑核或线程亲和性控制，因此高线程结果反映的是“默认调度下的整机表现”，不能逐核归因（见 §6.4）。
- **STREAM 为单线程实现**：25.226 GB/s 是单线程可持续带宽；多线程下实测有效带宽可超过该值（M5 在 8 线程下 70.953 GB/s、M4 65.360 GB/s），因此 Roofline 图中“高于带宽屋顶”的点不违反物理约束，需结合多核聚合带宽与缓存复用解释（见 §6.1）。
- **角色 B 的 Linux 容器（`logs/env-b.md`）不进入正式数据**：其 5 vCPU、STREAM 41.7 GB/s、FMA 235 GFLOP/s 与本机差异过大，混用会破坏“同一台机器”的口径。该环境的价值在于：三个 Python 脚本在 Linux 上同样跑通、且 `gen_matrix.py` 产物 sha256 与 Windows 完全一致。

### 3.4 评测流程、口径与数据质量

#### （1）测量网格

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
- **吞吐与带宽**：`gflops = 2*nnz / median_ms`（有效浮点运算，不随 L4 填充膨胀）；`bw_gbs = bytes_moved / median_ms`。CSR 的 `bytes_moved = 12*nnz + 8(n+1) + 8m + 8n`；ELL/SELL/BCSR 按补零后实际存储量计（见核心仓库 `README.additions.md` §3）。
- **转换开销**：L4 的 `convert_ms` 是一次性 CSR→格式转换的墙钟时间，**不计入 `median_ms`**，`fill_ratio_pct = 100*stored/nnz`；CSR 配置的 `convert_ms` 恒为 0、`fill_ratio_pct` 恒为 100。转换仅测一次、未做重复统计。
- **加速比与汇总**：`summary.csv` 对每个 `(matrix_id, config, threads)` 记录 `speedup = median_ms(L0) / median_ms`（同一矩阵的 L0 单线程为分母）与 `time_s = median_ms * repeat / 1000`（按单次调用耗时乘以样本数估算，不含 `batch` 倍率）。正文所有加速比均可按此式从 `raw.csv` 复算。
- **原始文件格式**：`raw.csv` 首行为 `# timestamp=2026-12-26T07:42:10+00:00 driver=tools/spmv_driver.exe`，其后为 **19 列**：`matrix_id, config, threads, n, m, nnz, warmup, repeat, batch, bytes_moved, median_ms, p95_ms, std_rel_pct, gflops, bw_gbs, max_rel_err, convert_ms, fill_ratio_pct, status`。

#### （2）正确性与错误处理

- 驱动以同矩阵的 L0 输出为参考，`max_rel_err = max|y−y_ref| / max(1, max|y_ref|)`；本次 55 行的最大值为 **1.117e-15**（M4 的 L1/L3），全部远低于 $10^{-12}$ 门限；无任何 `status != "ok"` 行。`bench.py` 还把成功行的 nnz 与 `manifest.json` 对比（不一致会告警），本次无告警。
- 若某配置返回 `status:"error"`（如 ELL/SELL 补零超过 1.2 亿槽位上限），`bench.py` 仍写入一行：`n, m, nnz` 取自 manifest，数值列留空、`status=error`，并继续后续配置；绘图脚本把这些位置留空并标 `ERR`。本次没有这类行；M4 的 ELL 填充虽达 2716.1%，但存储槽位约 54.2 M（< 120 M 上限），因此正常完成。

#### （3）稳定性与噪声

在 `--batch 10` 与关闭后台重负载（测量前确认游戏等已退出）的条件下，55 行 `std_rel_pct` 统计如下：

- 中位数 **10.33%**；**27 行 ≤ 10%**，**41 行 ≤ 15%**，最大 **39.0%**（M5 `L3@8`）。
- 超过 15% 的 14 行：M1（L0 29.0%、L3@2 34.2%、L3@16 17.1%）、M2（L3@8 20.5%、L3@16 24.6%）、M4（L3@4 15.0%、L3@8 26.7%）、M5（L0 16.9%、L1 15.3%、L3@2 15.5%、L3@4 22.4%、L3@8 39.0%、L3@16 27.5%、SELL 15.2%）。
- **M1 抖动**：中位数耗时仅 0.012–0.056 ms，处于毫秒以下计时区间，绝对工作量仅 5 万 nnz，**只作冒烟与正确性验证，不参与主结论的数值比较**。
- **高线程抖动**：L3@8/16 的 `std_rel_pct` 普遍偏高，来源是 Win11 后台调度、P/E 混合核与功耗管理；同一配置的 `median_ms` 在正式 run 中仍保持与低线程点一致的排序（见 `fig_scaling.png`）。此前 `batch=1` 试测时曾出现 55 行中仅 7–9 行 `std_rel_pct ≤ 10%`，该批数据已作废，不作为任何结论依据。

因此正文一律以中位数为主，并对 M1 与高线程的细粒度差值保持克制；不使用单次最小值或均值替代中位数；未采用锁频或绑核。

- **加速比舍入口径**：正文加速比沿用 `summary.csv` 的四位小数再四舍五入到三位；个别末位与由 `raw.csv` 直接相除相差 0.001（M5 `L1` 0.956 vs 0.955、M5 `L3@8` 3.331 vs 3.330），引用时以 `summary.csv` 为准（复核记录见 `report/review_b.md`）。

### 3.5 配置矩阵与数据覆盖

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

### 3.6 与核心仓库/资料仓库的接口

| 产物 | 生成命令 | 归属 / 是否入库 |
|---|---|---|
| `data/M1–M5.mtx`（约 304 MB） | `python scripts/gen_matrix.py --out ../spmvbench-docs/data --seed 20261224` | 资料仓库，`.gitignore` 忽略，不入库；可重建 |
| `data/manifest.json` | 同上 | 资料仓库，入库 |
| `results/raw.csv`、`results/summary.csv` | `python scripts/bench.py --driver tools/spmv_driver.exe --data ../spmvbench-docs/data --out ../spmvbench-docs/results/raw.csv --warmup 5 --repeat 30 --batch 10` | 资料仓库，入库 |
| `figures/fig_speedup.png`、`fig_scaling.png`、`fig_roofline.png` | `python scripts/plot_results.py --raw ../spmvbench-docs/results/raw.csv --out ../spmvbench-docs/figures --stream-gbs 25.226 --peak-gflops 913.8` | 资料仓库，入库 |
| `scripts/gen_matrix.py`、`bench.py`、`plot_results.py` | — | 核心仓库 `scripts/`，入库 |

---

## 6 总结与可复现说明

### 6.1 主要结论

以下结论全部限定在 `logs/env-a.md` 的 i7-14650HX 笔记本环境与 M1–M5 上，数值来自 `results/raw.csv` / `summary.csv`；M1 仅作冒烟与正确性参考，主结论以 M2–M5 为准。

1. **多线程是本次最稳定的正收益来源，拐点在 8 线程；16 线程相对 8 线程全面回落。** L3@8 相对 L0 的加速比为 M2 4.344×、M3 1.826×、M4 4.724×、M5 3.331×（M1 1.022×，仅冒烟），四个主矩阵均值约 3.56×；L3@4 为 2.972/1.775/2.700/1.946×；L3@16 回落到 3.973/1.805/3.563/2.650×（M1 0.520×）。8 线程的有效带宽为 M2 41.396、M3 33.040、M4 65.360、M5 70.953 GB/s，已经是单线程 STREAM Copy（25.226 GB/s）的 1.3–2.8 倍——多核把可用带宽吃了上去。继续加到 16 线程后所有矩阵都低于 8 线程，与 16C24T 混合核（8P+8E）在默认调度下把线程分散到 E 核 / P 核 SMT 兄弟、以及共享内存带宽接近饱和一致；由于未绑核，无法进一步区分“核间不均”与“带宽饱和”的占比（见 §6.4）。
2. **单线程 L1/L2 收益有限且高度依赖矩阵结构。** L1 相对 L0：M2 1.099×、M3 0.985×、M4 0.768×、M5 0.956×（M1 1.785×）；L2：M2 1.161×、M3 1.097×、M4 0.940×、M5 0.845×（M1 1.942×）。M2–M5 上 L1 均值约 0.95×、L2 均值约 1.01×；L1 仅 M2（随机 10 非零/行，1.099×）略高于 1，L2 仅 M2 与 M3（带状 32 非零/行，1.161×/1.097×）有小幅正收益。M5 上 L2 反而低于 L1（0.845× vs 0.956×），M4 上 L2 虽好于 L1（0.940× vs 0.768×）但仍低于 L0，说明 AVX2 `gather` 在 4 元组收集上本身的微码开销与 x 访问局部性不足，抵消了 FMA 的收益。55 个点的有效算术强度只有 0.0061–0.2032 FLOP/byte，比本机 Roofline 拐点 36–43 FLOP/byte 低 2–4 个数量级，单线程内核无论怎么改都很难突破带宽天花板。
3. **L4 格式的收益完全取决于结构，填充率与转换开销是两个硬约束。** 单线程下表现最好的格式点：M2 的 ELL 1.571×（填充 100.0%，转换 9.976 ms）；M3 的 SELL 1.143×、BCSR 1.089×；M5 的 SELL 1.154×（填充 100.1%，转换 7.343 ms）。相反，M4 的 ELL 填充率 2716.1%、中位耗时 36.62 ms（仅 0.052×），SELL 把全局最大行长惩罚降为片内最大行长（填充 473.1%、114.91 MB），但仍只有 0.280×；M2 的 BCSR 填充 1599.6%、0.137×；M5 的 BCSR 填充 399.3%、0.371×；M3 的 ELL 填充 100.0%，但内核本身慢于 L1，只有 0.813×。
   - **BCSR 在 M3 上为正的机制**：4×4 稠密块只存块数据与块指针，没有逐非零的 `colidx`；M3 带状结构的块内密度足够高（填充仅 112.5%），使 `bytes_moved` 从 CSR 的 81.60 MB 降到 63.00 MB（−22.8%），按“同带宽则加速约 $81.6/63.0\approx1.30\times$”的预期方向正确；实测相对 L0 为 1.089×，低于 1.30×，原因是 BCSR 的有效带宽只有 15.223 GB/s（L0 18.097、L1 17.831 GB/s），且 ISA 核验显示 BCSR 仅 128-bit SLP、无 FMA、无 gather（`logs/isa-a.md`）。即“流量降了 22.8%”是正收益来源，“内核带宽效率也降了约 16%”抵消了一部分。
   - **ELL 在 M4 上失效的机制**：填充把流量从 26.35 MB 放大到 652.00 MB（24.7×），即使 ELL 内核的有效带宽从 L0 的 13.837 GB/s 提升到 17.803 GB/s（1.29×），净效果仍被填充惩罚压到 0.052×。这正是“布局收益必须超过填充倍数”的定量例证；SELL 把流量降到 114.91 MB（4.36×），仍不足以抵消，只回到 0.280×。
   - **M5 SELL 为正的机制**：填充仅 100.1%，且 SELL 的分片行指针把 CSR 的逐行 `rowptr`（490,001 项）压缩成约 1.5 万个分片指针，`bytes_moved` 从 41.13 MB 降到 37.35 MB（−9.2%）；有效带宽同时从 L0 的 21.304 提升到 22.317 GB/s（+4.8%），两者叠加得到 1.154×。M5 的 ELL 也是 100.1% 填充（37.24 MB），但中位耗时 2.149 ms（0.898×），说明 ELL 的 `[slot][row]` 布局在 5 点模板（短行、槽位少）上不如 SELL 的 32 行分片紧凑。
4. **格式转换必须按“重复迭代”摊销，单次调用几乎全部不划算。** 以同为单线程的 L1 为对照（$k^*=\lceil \text{convert\_ms}/(t_{L1}-t_{fmt})\rceil$，仅当 $t_{fmt}<t_{L1}$ 有定义）：M2 的 ELL 约 9 次迭代回本、SELL 约 33 次；M3 的 SELL 约 30 次、BCSR 需 515 次；M5 的 SELL 约 22 次；M1（仅参考）ELL 36 次、SELL 232 次。M3 的 ELL、M2 的 BCSR、M4 的全部三种格式、M5 的 ELL/BCSR 因单次内核已慢于 L1，$k^*$ 不存在。即：**ELL/SELL 适合 M2/M3/M5 这类行长均匀、需反复做 SpMV 的迭代求解场景（9–33 次迭代即可回本）；BCSR 的转换成本（M3 需 225 ms）使其只在超长迭代且块结构明显时才有意义。**
5. **Roofline 与实测带宽的一致性及“超屋顶”解释。** 55 个点的算术强度为 0.0061–0.2032 FLOP/byte，实测吞吐 0.109–9.901 GFLOP/s（最高点为 M4 L3@8），有效带宽 9.530–70.953 GB/s（最高点为 M5 L3@8）。对照单线程 STREAM Copy 25.226 GB/s：55 点中有 22 点在其上方，其中 8 点是 M1（0.72 MB 工作集全程驻留 L3，不作为主结论），另 14 点全部是 L3 多线程（M2/M3/M4/M5 的 L3@2/4/8/16 中满足带宽 > 25.226 GB/s 的点，M2 从 4 线程起、M3/M5 从 2 线程起、M4 从 4 线程起）。原因是 STREAM 基准为单线程，而 L3 是多核聚合带宽；同时 `bytes_moved` 把 `x` 只计一次，而 M3/M5 的带状/模板结构下 `x` 在行间高度复用、`M4` 工作集（26.35 MB）接近 L3 容量，实际 DRAM 流量低于模型计费字节。**单线程下 M2–M5 的最高有效带宽为 M5 SELL 的 22.317 GB/s，低于 Copy 屋顶，符合物理约束；超屋顶点应解读为“多核聚合 + 缓存复用”，不应当作突破 DRAM 带宽。**

### 6.2 可复现命令与耗时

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

# 3) 生成三张图（本机 2.7 s）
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

### 6.3 三张图图注

> 图号按本稿写作顺序（speedup / scaling / roofline）给出；A 合入终稿时请按报告模板统一编号。

- **图（`fig_speedup.png`）**：M1–M5 下 L1、L2、ELL、SELL、BCSR 与 L3@16T 相对同矩阵 L0（单线程）的加速比，虚线为 1.0× 基线，柱顶数字为加速比值；本次数据无 error 行，若有 error 会在对应位置留空并标 `ERR`。可见单线程各配置大多在 1.0× 附近或以下（M2 的 ELL 1.57×、M4 的 ELL 0.05× 是两个极端），真正拉开差距的是多线程：L3@16T 在 M2/M4 上仍有 3.97×/3.56×，在 M5 为 2.65×、M3 为 1.81×、M1 为 0.52×。
- **图（`fig_scaling.png`）**：L3 的加速比（左轴，实线）与有效带宽（右轴，点线）随线程数 1/2/4/8/16 的变化，黑虚线为理想线性 $S=T$。M2–M5 的加速比与带宽均在 **8 线程**达到峰值（M2 4.34×/41.4 GB/s、M3 1.83×/33.0 GB/s、M4 4.72×/65.4 GB/s、M5 3.33×/71.0 GB/s），16 线程全部回落（M2 3.97×、M3 1.81×、M4 3.56×、M5 2.65×）；M1 从 1 线程即开始下降（0.72 MB 工作量过小，线程开销占主导）。
- **图（`fig_roofline.png`）**：55 个 ok 配置的算术强度（$2\cdot\text{nnz}/\text{bytes\_moved}$）与实测 GFLOP/s（双对数轴），黑实线为 25.226 GB/s 的 STREAM Copy 带宽屋顶，红虚线为 913.8 GFLOP/s 的 FMA 计算屋顶（拐点约 36 FLOP/byte，远在横轴右侧）。全部点位于拐点左侧 2–4 个数量级，说明 SpMV 在本机完全处于带宽受限区；M1 的点高于 DRAM 屋顶是因为其 0.72 MB 工作集全程驻留 L3，多线程 L3 点高于单线程 STREAM 屋顶是因为展示了多核聚合带宽（见 §6.1 第 5 条）。

### 6.4 局限、未完成项与后续

1. **测量噪声尚未根治**：Windows 11 家庭版笔记本存在后台进程与 P/E 混合核，55 行中 27 行 `std_rel_pct ≤ 10%`、41 行 ≤ 15%，L3@8/16 行最高达 39.0%。已用 `--batch 10` 与关闭后台重负载缓解并以中位数为主，但无法像 Linux `taskset`/`perf` 环境那样严格隔离；因此 M1 与高线程的细粒度差值只作趋势参考，不作为强结论。
2. **16 线程相对 8 线程回落的机制未完全证实**：现象是 M2–M5 的 L3@16 全部低于 L3@8（见 §6.1 第 1 条），既可能来自 8P+8E 混合核调度不均，也可能来自单通道 DDR5-5600 带宽饱和；本实验未做绑核、未关闭 E 核、未测每线程计时，不能把原因唯一归到其中一项。后续可用 `SetThreadAffinityMask` / `OMP_PROC_BIND` 做 P 核绑定对照。
3. **无 `perf` 硬件计数器**：未采 CPI、cache-misses、LLC-load-misses，只能用 STREAM 带宽 + FMA 峰值做实测屋顶，缺少硬件计数器层面的“为什么”；若后续环境可用 `perf stat`，应补 CPI/未命中率分析并入 §4/§5。
4. **STREAM 只测了单线程**：25.226 GB/s 是单线程屋顶，Roofline 对多线程配置偏保守；建议后续用多线程 `bw_stream` 或 `--threads` 扩展补一条“聚合带宽屋顶”，以定量解释 L3 多线程点高于单线程 STREAM 的部分（现有解释依赖 `bytes_moved` 模型与 `x` 复用，未经计数器验证）。
5. **L4 只测了单线程与单次转换**：转换开销仅测一次、未做重复统计，也未做“转换 + k 次 SpMV”的端到端实测；§6.1 的 $k^*$ 是按公式由 `raw.csv` 推算的摊销点，不是实测。多线程 ELL/SELL/BCSR 未在计划内，也未做。
6. **M4 的 ELL 未触发 1.2 亿槽上限**：实际 max 行长 542、槽位约 54.2 M，故不存在 error 行，只有 2716% 填充的负优化；若希望展示“超限报错”的失效模式，需要把 M4 的 $\sigma$ 或上界调大（会改变 manifest 与全部数据，需双方同意后统一重跑，本次不做）。
7. **合成矩阵的边界**：未引入 SuiteSparse 真实矩阵，结论只对 M1–M5 这几类结构成立；真实应用矩阵的块结构、图结构可能落在两者之间，后续可补 1–2 个公开真实矩阵（附 DOI/许可/sha256）以增强外部效度。
8. **平台验证与正式数据分离**：`logs/env-b.md` 的 Linux 5 vCPU 数据仅用于验证脚本可移植性与生成结果一致性（5 个矩阵 sha256 与 Windows 完全一致），正式结论全部基于 `logs/env-a.md` 的 i7-14650HX 笔记本；两套绝对数值不可混用。
