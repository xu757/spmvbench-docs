# results/ 原始测量数据

由核心仓库 `scripts/bench.py` 调用 `tools/spmv_driver.exe` 产出，**原始数据，禁止手工修改**。

```powershell
# 在核心仓库目录下运行
python scripts/bench.py --driver tools/spmv_driver.exe --data ../spmvbench-docs/data `
       --out ../spmvbench-docs/results/raw.csv --warmup 5 --repeat 30 --batch 10
```

| 文件 | 内容 |
|---|---|
| `raw.csv` | 每行一次测量（共 55 行）：`matrix_id, config, threads, n, m, nnz, warmup, repeat, batch, bytes_moved, median_ms, p95_ms, std_rel_pct, gflops, bw_gbs, max_rel_err, convert_ms, fill_ratio_pct, status`（19 列）；首行为 `# timestamp=... driver=...` |
| `summary.csv` | 每个 `(matrix_id, config, threads)` 相对同矩阵 L0 的 `speedup = median_ms(L0) / median_ms` 与 `time_s = median_ms * repeat / 1000` |

状态：✅ 2026-12-26 正式数据（A 笔记本，`--warmup 5 --repeat 30 --batch 10`）：55 ok / 0 error，最大相对误差 1.117e-15，记录见 `../logs/bench-a.md`。`.mtx` 不入库，可用 `scripts/gen_matrix.py --seed 20261224` 重建。
