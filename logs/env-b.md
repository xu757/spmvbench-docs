# 角色 B 测量环境快照（Linux 验证机，2026-12-26）

> **用途说明（角色 A 于 2026-12-26 补记）**：本文件记录角色 B 交付脚本时所在 Linux 容器环境（5 vCPU / AMD EPYC 9K65）。B 的 `results`、`figures`、`section3_6_draft.md` 初稿曾在该环境产出，用来验证脚本可运行与可复现性；**该环境不是约定统一测量机，其数据与图表已由 A 笔记本正式测量（`logs/bench-a.md`、`logs/env-a.md`）整批替换，不用于最终报告数值**。下文保留作为验证记录。

> 原记录说明：B 交付时提交的 `data/manifest.json`、`results/raw.csv`、`results/summary.csv` 与 `figures/*.png` 曾由本环境产出；A 已按统一测量机（`logs/env-a.md`）整批重跑并替换正式数据（`logs/bench-a.md`）。本环境仅保留作脚本可移植性与可复现性的验证记录。

## 硬件（虚拟化环境）

| 项 | 值 |
|---|---|
| CPU | AMD EPYC 9K65 192-Core Processor（虚拟化，5 vCPU，1 thread/core） |
| 缓存 | L1d 144 KiB（3 个实例）、L2 3 MiB（3 个实例）、L3 32 MiB（1 个实例） |
| 内存 | 8.2 GiB（容器内可见） |
| 指令集 | 支持 AVX2 / FMA / AVX-512（`lscpu` 可见 avx2、fma、avx512f 等） |
| 平台 | 虚拟化容器（`lscpu` 显示 Hypervisor，5 vCPU 配额）；主机名 `cubebox-*` |
| 限制 | 仅 5 个逻辑核：`L3 --threads 8/16` 属于超订，不能作为多核扩展性上限 |

## 软件与工具链

| 工具 | 版本 / 来源 |
|---|---|
| 操作系统 | Ubuntu 22.04 容器（内核 Linux 6.6.69 x86_64） |
| GCC | 13.3.0（Ubuntu 13.3.0-6ubuntu2~24.04.1） |
| GNU Make | 4.3 |
| Python | 3.11.1（脚本仅用标准库） |
| matplotlib / numpy | 3.10.9 / 2.3.5（绘图与数值处理） |
| Git | 2.43.0 |
| perf | 不可用（`perf` 命令不存在，无法采 CPI / cache-misses） |

构建与自检（Linux）：

```bash
cd spmvbench
make COMMON="-std=gnu11 -Wall -Wextra -Iinclude" check
```

- Linux 下 `tools/spmv_driver.c` 使用 `clock_gettime`，Makefile 的 `COMMON` 为 `-std=c11`，需临时覆盖 `COMMON` 为 `-std=gnu11` 才能通过编译；Windows/MinGW 下无需该覆盖。
- `test_kernels` PASS（含 4×4 手算与 70×50 结构化矩阵）；
- `test_edge_cases` 24 checks, 0 failed: PASS；
- `bw_stream --self-test`、`cpu_peak --self-test` 均 SELF-TEST PASS；
- 7 个配置（L0/L1/L2/L3/ELL/SELL/BCSR）的 `spmv_driver` 冒烟输出均为 `status:"ok"`。

## STREAM 风格带宽实测（单线程）

命令：

```bash
./tools/bw_stream --n 16000000 --warmup 3 --repeat 20 --id sandbox_b
```

两次运行（同一命令同一环境；虚拟化环境存在 7–12% 的机间波动，报告取较保守的第一次）：

```json
{"bench":"stream","version":"1.0.0","id":"sandbox_b","n":16000000,"warmup":3,"repeat":20,"scalar":3.0,"copy_ms":6.131814,"copy_gbs":41.749,"copy_std_pct":2.954,"scale_ms":6.270212,"scale_gbs":40.828,"scale_std_pct":4.344,"add_ms":10.146174,"add_gbs":37.847,"add_std_pct":2.656,"triad_ms":10.243053,"triad_gbs":37.489,"triad_std_pct":4.580,"best_kernel":"Copy","best_gbs":41.749,"status":"ok"}
{"bench":"stream","version":"1.0.0","id":"sandbox_b","n":16000000,"warmup":3,"repeat":20,"scalar":3.0,"copy_ms":5.649460,"copy_gbs":45.314,"copy_std_pct":2.665,"scale_ms":6.015315,"scale_gbs":42.558,"scale_std_pct":2.981,"add_ms":9.090342,"add_gbs":42.243,"add_std_pct":1.408,"triad_ms":9.105612,"triad_gbs":42.172,"triad_std_pct":1.060,"best_kernel":"Copy","best_gbs":45.314,"status":"ok"}
```

- 3 个 `double` 数组 × 1600 万元素（3 × 122 MiB，总量远超 32 MiB L3）。
- **Roofline 带宽天花板取 Copy 41.749 GB/s**（Triad 37.489 GB/s 作保守参考），绘图命令使用 `--stream-gbs 41.749`。
- 注意：`bw_stream` 为单线程实现，`L3@4` 等多线程配置的聚合带宽（实测 100–132 GB/s）会超过该单线程 STREAM 值，报告分析时需说明这一点（见第 6 节）。

## 双精度 FMA 计算峰值微基准

```bash
./tools/cpu_peak --iter 8388608 --warmup 5 --repeat 50 --threads 4 --id t4
```

代表输出（4 线程稳定，std 3.3%）：

```json
{"bench":"cpu_peak","version":"1.0.0","id":"t4","iter":8388608,"warmup":5,"repeat":50,"threads":4,"scalar_st_ms":9.143902,"scalar_st_gflops":14.678,"scalar_st_std_pct":2.345,"avx2_st_ms":9.138391,"avx2_st_gflops":58.749,"avx2_st_std_pct":0.369,"avx2_mt_ms":9.132996,"avx2_mt_gflops":235.135,"avx2_mt_std_pct":3.272,"status":"ok"}
```

| 微内核 | 线程 | GFLOP/s | std | 说明 |
|---|---|---|---|---|
| 标量双精度 FMA | 1 | 14.7 | 0.4% | 8 条独立累加链 |
| AVX2 4 路 FMA | 1 | 58.9 | 0.4% | 恰为标量 4 倍 |
| AVX2 4 路 FMA | 2 | 117.7 | 1.7% | 线性扩展 |
| AVX2 4 路 FMA | 4 | **235.1** | 3.3% | 线性扩展，作为计算天花板 |
| AVX2 4 路 FMA | 5 | 291.2 | 57.1% | 第 5 线程抖动很大，不采用 |

- 计算天花板取 **235.1 GFLOP/s**（4 线程稳定值）；`5 线程 291 GFLOP/s` 的样本标准差 57%，只作参考。
- 与 STREAM Copy 41.749 GB/s 组合，Roofline 拐点约 **235.1 / 41.749 ≈ 5.6 FLOP/byte**。

## 脚本运行记录（本次数据产出）

```bash
# 1) B-1 生成矩阵与 manifest（13.6 s，data/ 下 291 MB .mtx，不入库）
python3 scripts/gen_matrix.py --out ../spmvbench-docs/data --seed 20261224

# 2) B-2 全网格测量（55 次测量，34.5 s，55 ok / 0 error）
python3 scripts/bench.py --driver tools/spmv_driver \
    --data ../spmvbench-docs/data \
    --out ../spmvbench-docs/results/raw.csv \
    --warmup 5 --repeat 30

# 3) B-3 绘图（约 1.1 s）
python3 scripts/plot_results.py --raw ../spmvbench-docs/results/raw.csv \
    --out ../spmvbench-docs/figures \
    --stream-gbs 41.749 --peak-gflops 235.1
```

- Windows 上对应 `python scripts\gen_matrix.py ...`、`--driver tools\spmv_driver.exe`，其余参数相同。
- 未做锁频 / 绑核；每行取 `repeat=30` 次的中位数，`std_rel_pct` 见 `raw.csv`。
