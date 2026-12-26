# data/ 测试矩阵与 manifest

- 本目录只提交 `manifest.json`（矩阵规格与统计），**`.mtx` 文件不入库**（`*.mtx` 已被 `.gitignore` 忽略）。
- `.mtx` 由核心仓库 `scripts/gen_matrix.py` 以固定种子 `20261224` 生成，可完全复现；矩阵规格与来源说明见 `docs/data-sources.md`。

```powershell
# 在核心仓库目录下运行（生成到本目录）
python scripts/gen_matrix.py --out ../spmvbench-docs/data --seed 20261224
```

`manifest.json` 字段（每个矩阵）：`name, n, m, nnz, bytes_est, min_row_len, median_row_len, max_row_len, fill_ratio_pct, file, sha256`。

状态：✅ 已由 `scripts/gen_matrix.py --seed 20261224` 生成并提交；A 笔记本重生成后 5 个 sha256 与角色 B 的 Linux 环境结果逐个一致。`.mtx` 约 304 MB，不入库。
