# 跨平台复现验证记录（角色 B，Linux 验证环境）

- 时间：2026-12-27 14:24–14:26 CST（UTC+8）
- 环境：角色 B 的 Linux 验证容器（Ubuntu 22.04，AMD EPYC 9K65 5 vCPU，GCC 13.3.0，Python 3.11.1，详见 `logs/env-b.md`）
- 代码版本：核心仓库 `main` `a843fcb`（工作区额外包含本轮新增的 `scripts/verify_results.py`、`scripts/run_all.py`、`scripts/export_tables.py` 与 `scripts/README.md`、`scripts/tests/test_scripts.py`）
- 目的：验证脚本与测量链路可移植、矩阵可逐字节重建、正确性指标可复现；**本文件数据不进入正式报告数值**（正式数据统一测量机为 A 笔记本，`logs/bench-a.md`）

## 1. 做了什么

```bash
cd ~/spmv-lab/spmvbench
# 1) 构建与 C 自检（Linux 下需覆盖 COMMON，见 env-b.md）
make check COMMON="-std=gnu11 -Wall -Wextra -Iinclude"     # 通过：test_kernels PASS、24 checks 0 failed、两个 --self-test PASS、7 个 config 冒烟 ok

# 2) 数据一致性门禁：核对本机 .mtx 的 SHA-256 与 manifest、raw/summary 自洽
python3 scripts/verify_results.py --data ../spmvbench-docs/data \
    --results ../spmvbench-docs/results --figures ../spmvbench-docs/figures
# RESULT: PASS (0 error(s), 0 warning(s))，55 ok / 0 error / max_rel_err 1.117e-15

# 3) 用与正式测量相同的协议在新目录重跑全网格（不覆盖正式数据）
python3 scripts/bench.py --driver tools/spmv_driver \
    --data ../spmvbench-docs/data --out ../spmvbench-docs/results/validation_b/raw.csv \
    --warmup 5 --repeat 30 --batch 10
# done: 55 ok, 0 error, 79.6s total

# 4) 对验证数据再跑一次独立校验
python3 scripts/verify_results.py --data ../spmvbench-docs/data \
    --results ../spmvbench-docs/results/validation_b
# RESULT: PASS (0 error(s), 0 warning(s))
```

产物：`results/validation_b/raw.csv`、`results/validation_b/summary.csv`（已入库，附 `README.md` 说明非正式用途）。

## 2. 不随平台变化的量：完全复现

| 量 | 正式数据（A 笔记本） | 验证数据（B Linux） |
|---|---|---|
| 5 个矩阵 `.mtx` 的 SHA-256 | `manifest.json` 记录值 | **逐个一致**（`verify_results.py` 重算哈希通过） |
| 矩阵规格 `n, m, nnz` | 5 个矩阵 × 11 配置逐行一致 | 一致 |
| `fill_ratio_pct`（15 个 L4 单元格） | 100.0 / 100.5 / 1577.4 / 112.5 / … / 2716.1 等 | **全部相同**（按定义由矩阵决定） |
| 最大 `max_rel_err`（55 行） | 1.117e-15 | **1.117e-15** |
| 错误行数 | 0（55 ok） | 0（55 ok） |
| CSV 结构（19 列 raw / 13 列 summary、注释行） | 一致 | 一致 |

这些量与机器无关，说明“同一输入 + 同一实现”在另一套 OS/编译器（GCC 13.3 vs 16.2）/架构下给出的正确性与存储指标完全一致。

## 3. 随平台变化的量：趋势一致、数值不同

| 指标 | 正式数据（i7-14650HX 16C24T） | 验证数据（5 vCPU 容器） |
|---|---|---|
| L3 最佳线程数（M2/M3/M4/M5） | 8、8、8、8 | 8（16T 持平）、4、4、4 |
| L3 最佳加速比 | M2 4.34×、M3 1.83×、M4 4.72×、M5 3.33× | M2 3.64×、M3 3.15×、M4 3.84×、M5 2.52× |
| L3@16T（超订）相对最佳值 | 回落（M2 3.97、M4 3.56、M5 2.65） | 不再提升或回落（M2 3.64、M4 2.63、M5 2.33） |
| L4 最优格式 | M2 ELL 1.571×、M3 SELL 1.143×、M4 SELL 0.280×、M5 SELL 1.154× | M2 ELL 1.514×、M3 BCSR 1.197×、M4 SELL 0.387×、M5 SELL 0.691× |
| L4 最差格式 | M2 BCSR 0.137×、M3 ELL 0.813×、M4 ELL 0.052×、M5 BCSR 0.371× | M2 BCSR 0.216×、M3 ELL 0.729×、M4 ELL 0.077×、M5 BCSR 0.324× |
| L0 有效带宽 | 9.5–24.6 GB/s | 10.5–37.8 GB/s（缓存/内存差异） |
| `std_rel_pct` 中位 / 最大 | 10.33% / 39.0% | 3.57% / 23.9% |

解读：

- **最佳线程数随物理核数走**：Linux 容器只有 5 个 vCPU，4 线程后即饱和/超订；A 笔记本 8 个性能核，8 线程最优、16 线程回落。与报告 §4.3 / §5.4 关于“超过物理核数后收益消失”的解释一致，属于同一规律在不同核数机器上的再现。
- **L4 的强弱排序大体稳定**：ELL/SELL 在行长安定或中等偏斜矩阵上占优、BCSR 因块填充与大转换开销垫底，M4（重尾）三种格式全部远低于 1；个别边界排序（如 M3 的 SELL vs BCSR、M5 的 SELL 是否仍 >1）因微架构与计时噪声在 1.0 附近翻转，说明这类“接近 1×”的结论只在统一测量机上有意义——这正是报告坚持“所有正式数值来自同一台机器”的原因。
- **L1/L2 的两平台差异**：正式机 M2 的 L1/L2 为 1.099×/1.161×，验证机为 0.911×/1.274×，方向不完全一致；说明 flags/SIMD 的收益对编译器版本与缓存层次敏感，报告只作“收益有限”的定性结论是稳妥的。

## 4. 结论

1. 三个 Python 脚本 + 驱动 + 数据格式在 Linux/GCC 13.3 下可完整复现，`verify_results.py` 两个数据集均 PASS；
2. 正确性与存储指标（`sha256`、`n/m/nnz`、`fill_ratio_pct`、`max_rel_err`、错误行数）跨平台完全一致；
3. 时间类指标依赖硬件，正式报告只用统一测量机数据；本目录仅作为可复现性旁证保留。
