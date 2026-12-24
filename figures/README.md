# figures/ 结果图

由核心仓库 `scripts/plot_results.py` 从 `../results/raw.csv` 生成（PNG，图内文字用英文避免缺字体）。

| 文件 | 内容 |
|---|---|
| `fig_speedup.png` | 各矩阵下 L1 / L2 / ELL / SELL / BCSR / L3@16T 相对 L0 的加速比（分组柱状图） |
| `fig_scaling.png` | L3 线程扩展：加速比与带宽随线程数变化（1/2/4/8/16），含线性理想线 |
| `fig_roofline.png` | 算术强度（2·nnz / bytes_moved）vs 实测 Gflops，含带宽天花板与峰值计算天花板 |

状态：⏳ 待 B-3 产出。
