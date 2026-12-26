# figures/ 结果图

三张数据图由核心仓库 `scripts/plot_results.py` 从 `../results/raw.csv` 生成；结构图 `fig_system.png` 为报告制图阶段生成的系统结构/数据流示意图（不依赖 `raw.csv`）。均为 PNG，图内文字用英文避免缺字体。

| 文件 | 内容 | 终稿图号 |
|---|---|---|
| `fig_speedup.png` | 各矩阵下 L1 / L2 / ELL / SELL / BCSR / L3@16T 相对 L0 的加速比（分组柱状图） | 图 4-1 |
| `fig_scaling.png` | L3 线程扩展：加速比与带宽随线程数变化（1/2/4/8/16），含线性理想线 | 图 4-2 |
| `fig_roofline.png` | 算术强度（2·nnz / bytes_moved）vs 实测 Gflops，含带宽天花板与峰值计算天花板 | 图 4-3 |
| `fig_system.png` | SpMVBench 系统结构/数据流：M1–M5 生成 → 分层内核与 `spmv_driver` → `bench.py`/`raw.csv` → `plot_results.py`/三张数据图；含 `bw_stream`/`cpu_peak` 实测屋顶与 `make check` 门禁 | 图 2-1 |

状态：✅ 三张数据图于 2026-12-26 由 A 笔记本正式 `results/raw.csv` 重新生成，命令：
`python scripts/plot_results.py --raw ../spmvbench-docs/results/raw.csv --out ../spmvbench-docs/figures --stream-gbs 25.226 --peak-gflops 913.8`。
结构图 `fig_system.png` 于 2026-12-26 由 `figures/make_system_fig.py`（matplotlib，脚本随本目录提交）生成，与 `report/final_report.md` 一并提交。
