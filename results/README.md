# results/ 原始测量数据

由核心仓库 `scripts/bench.py` 调用 `tools/spmv_driver.exe` 产出，**原始数据，禁止手工修改**。

```powershell
# 在核心仓库目录下运行
python scripts/bench.py --driver tools/spmv_driver.exe --data ../spmvbench-docs/data `
       --out ../spmvbench-docs/results/raw.csv --warmup 5 --repeat 30
```

| 文件 | 内容 |
|---|---|
| `raw.csv` | 每行一次测量：`matrix_id, config, threads, n, m, nnz, warmup, repeat, bytes_moved, median_ms, p95_ms, std_rel_pct, gflops, bw_gbs, max_rel_err, convert_ms, fill_ratio_pct, status` |
| `summary.csv` | 每个 `(matrix_id, config, threads)` 相对同矩阵 L0 的 `speedup = median_ms(L0) / median_ms` |

状态：⏳ 待 B-2 产出。
