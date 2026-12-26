# M1–M5 全网格正式测量记录（A 笔记本，统一测量机）

- 采集时间：2026-12-26 15:40–15:46（UTC+8）
- 测量机：角色 A 笔记本（Lenovo 83DG，i7-14650HX 16C24T，见 `env-a.md`）
- 工具链：GCC 16.2.0（WinLibs）、GNU Make 4.4.1、Python 3.13.14、matplotlib 3.11.2 / numpy 2.5.5
- 驱动/脚本：核心仓 `tools/spmv_driver.exe` v0.3.0（含 `--batch`）、`scripts/gen_matrix.py`、`scripts/bench.py`、`scripts/plot_results.py`

## 1. 复现命令

```powershell
# 在核心仓根目录 spmvbench/ 下执行（tools/spmv_driver.exe 需 WinLibs bin 在 PATH）
python scripts\gen_matrix.py --out ..\spmvbench-docs\data --seed 20261224
python scripts\bench.py --driver tools\spmv_driver.exe --data ..\spmvbench-docs\data ^
    --out ..\spmvbench-docs\results\raw.csv --warmup 5 --repeat 30 --batch 10
python scripts\plot_results.py --raw ..\spmvbench-docs\results\raw.csv ^
    --out ..\spmvbench-docs\figures --stream-gbs 25.226 --peak-gflops 913.8
```

## 2. 产物与耗时

| 步骤 | 结果 | 耗时 |
|---|---|---|
| `gen_matrix.py`（seed 20261224） | 5 个矩阵共约 304 MB（十进制；约 290 MiB），`manifest.json` 中 5 个 sha256 与角色 B 在 Linux 验证环境生成的值逐个一致 | 35.5 s |
| `bench.py`（warmup 5 / repeat 30 / batch 10） | 55 次测量：**55 ok / 0 error**，最大 `max_rel_err = 1.117e-15`（门限 1e-12） | 108.8 s |
| `plot_results.py` | 生成 `fig_speedup.png`、`fig_scaling.png`、`fig_roofline.png` | 2.7 s |

- `batch=10`：每个计时样本内连续执行 10 次核函数，`median_ms`/`p95_ms` 为除以 10 后的单次调用耗时；用于摊薄 Windows 后台调度的抖动（见 `env-a.md` 测量约定）。
- 正式 run 之前有两次试测（`batch=1`）因后台游戏（ZenlessZoneZero，实测 5 s 占约 9 s CPU，即约 2 个逻辑核）导致 55 行中仅 7–9 行 `std_rel_pct ≤ 10%`，已作废并整批重跑；本文件对应的 `results/raw.csv` 为关闭后台重负载并启用 `batch=10` 后的正式数据。

## 3. 稳定性统计（`results/raw.csv`）

- 55 行 `std_rel_pct`：中位数 **10.33%**，≤10% 共 **27 行**，≤15% 共 **41 行**，最大 **39.0%**（M5 `L3@8`）。
- 超过 15% 的 14 行：M1（L0、L3@2、L3@16）、M2（L3@8、L3@16）、M4（L3@4、L3@8）、M5（L0、L1、L3@2、L3@4、L3@8、L3@16、SELL）。
- 特征：单线程 L0/L1/L2 的 `std_rel_pct` 多为 3–13%；多线程（L3@8/16）与极小矩阵 M1 抖动较大。M1 单次仅 0.012–0.056 ms，仅作冒烟与正确性，不参与主要结论。
- 抖动来源：Win11 笔记本后台进程、P/E 混合核与功耗管理；未锁频、未绑核，以 `median_ms` 为主指标，并在报告 §3.4、§5.4 如实说明。

## 4. 结果摘要（正式数据，`results/summary.csv`）

- 单线程 L1/L2 相对 L0：M2 为 1.10× / 1.16×，M3 为 0.99× / 1.10×，M4 为 0.77× / 0.94×，M5 为 0.96× / 0.85×（M1 仅冒烟）；收益有限且随矩阵结构变化。
- L3 多线程（相对 L0）：@8 为 M2 4.34×、M3 1.83×、M4 4.72×、M5 3.33×；@16 低于或接近 @8（M2 3.97×、M3 1.81×、M4 3.56×、M5 2.65×），见 `fig_scaling.png`。
- L4 单线程相对 L0：M2 ELL 1.57×、SELL 1.18×、BCSR 0.14×；M3 SELL 1.14×、BCSR 1.09×、ELL 0.81×；M4 全部大幅负优化（ELL 0.05×、SELL 0.28×、BCSR 0.10×，填充率 2716%/473%/1597%）；M5 SELL 1.15×、ELL 0.90×、BCSR 0.37×。
- Roofline：STREAM Copy 25.226 GB/s、Triad 21.398 GB/s；FMA 峰值 70.4 Gflops（单线程）/ 约 913.8 Gflops（24 线程）；拐点约 36–43 flop/byte；全部 55 点 AI 为 0.0061–0.2032 flop/byte，远在拐点左侧。

> 完整数值见 `results/raw.csv`、`results/summary.csv` 与 `figures/*.png`；正文数值由 `draft_a.md`（第 1、2、4、5 节）与 `section3_6_draft.md`（第 3、6 节）引用并可在 CSV 中逐行核对。
