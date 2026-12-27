# 跨平台复现验证数据集（仅验证用，不进入正式结果）

本目录是角色 B 在 **Linux 验证环境**（5 vCPU AMD EPYC 9K65 容器，见 `logs/env-b.md`）上用与正式测量**同一套矩阵、同一驱动协议、同一命令**重跑的全网格数据，用来验证：

1. `gen_matrix.py` 生成的矩阵与正式测量机逐字节一致（`verify_results.py` 用 `manifest.json` 的 SHA-256 核对本目录所用 `.mtx`，全部通过）；
2. `bench.py` / `spmv_driver` 在 Linux/GCC 13.3 下产出的 CSV 结构与正确性指标与 Windows/MinGW 完全一致；
3. 时间类指标（加速比、带宽、最佳线程数）随硬件变化，正式报告数值**只使用统一测量机**（角色 A 笔记本，`logs/bench-a.md`）的 `results/raw.csv`。

| 文件 | 内容 |
|---|---|
| `raw.csv` | 55 行（5 矩阵 × 11 配置），55 ok / 0 error，`--warmup 5 --repeat 30 --batch 10` |
| `summary.csv` | 相对同矩阵 L0 的 `speedup` 与 `time_s` |

采集时间：2026-12-27 14:24（CST）；命令（核心仓库根目录）：

```bash
make check COMMON="-std=gnu11 -Wall -Wextra -Iinclude"
python3 scripts/bench.py --driver tools/spmv_driver \
    --data ../spmvbench-docs/data --out ../spmvbench-docs/results/validation_b/raw.csv \
    --warmup 5 --repeat 30 --batch 10
python3 scripts/verify_results.py --data ../spmvbench-docs/data \
    --results ../spmvbench-docs/results/validation_b
```

耗时 79.6 s；`verify_results.py` 结果 `RESULT: PASS (0 error(s), 0 warning(s))`，`max_rel_err` 最大 1.117e-15。

**注意**：本目录数据**不是**正式数据，不参与报告第 4 节表格与三张图的生成；正式口径与对比分析见 `logs/repro-b.md`。
