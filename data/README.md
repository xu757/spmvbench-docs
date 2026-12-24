# data/ 测试矩阵与 manifest

- 本目录只提交 `manifest.json`（矩阵规格与统计），**`.mtx` 文件不入库**（`*.mtx` 已被 `.gitignore` 忽略）。
- `.mtx` 由核心仓库 `scripts/gen_matrix.py` 以固定种子 `20261224` 生成，可完全复现；矩阵规格与来源说明见 `docs/data-sources.md`。

```powershell
# 在核心仓库目录下运行（生成到本目录）
python scripts/gen_matrix.py --out ../spmvbench-docs/data --seed 20261224
```

`manifest.json` 字段（每个矩阵）：`name, n, m, nnz, bytes_est, min_row_len, median_row_len, max_row_len, fill_ratio_pct`。

状态：⏳ 待 B-1 生成后提交（当前为空）。
