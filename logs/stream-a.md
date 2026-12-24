# STREAM 内存带宽实测（Roofline 带宽天花板）

- 采集时间：2026-12-25 00:23（UTC+8）
- 测量机：角色 A 笔记本（Lenovo 83DG，i7-14650HX，16GB DDR5-5600 单条，见 `env-a.md`）
- 工具：核心仓库 `tools/bw_stream.c`（v1.0.0，`-O3 -march=native -funroll-loops`）
- 命令（在核心仓库目录）：

```powershell
.\tools\bw_stream.exe --n 16000000 --warmup 3 --repeat 20 --id a_laptop_ddr5_5600
```

- 规模：3 个 `double` 数组 × 1600 万元素 = 3 × 122 MiB（总 366 MiB，远大于 30 MB L3）；`scalar = 3.0`。
- 计时：每内核预热 3 遍、正式 20 遍取中位数；`std_pct` 为样本相对标准差。

## 原始输出（JSON 一行）

```json
{"bench":"stream","version":"1.0.0","id":"a_laptop_ddr5_5600","n":16000000,"warmup":3,"repeat":20,"scalar":3.0,"copy_ms":10.148250,"copy_gbs":25.226,"copy_std_pct":7.009,"scale_ms":14.792100,"scale_gbs":17.307,"scale_std_pct":2.332,"add_ms":19.753400,"add_gbs":19.440,"add_std_pct":3.132,"triad_ms":17.945800,"triad_gbs":21.398,"triad_std_pct":3.740,"best_kernel":"Copy","best_gbs":25.226,"status":"ok"}
```

## 汇总

| 内核 | 每次流量 | median_ms | 实测带宽 (GB/s) | 相对标准差 |
|---|---|---|---|---|
| Copy（`c = a`） | 16 B/elem | 10.148 | **25.226** | 7.0% |
| Scale（`b = 3c`） | 16 B/elem | 14.792 | 17.307 | 2.3% |
| Add（`c = a + b`） | 24 B/elem | 19.753 | 19.440 | 3.1% |
| Triad（`a = b + 3c`） | 24 B/elem | 17.946 | **21.398** | 3.7% |

- 理论峰值：DDR5-5600 单条单通道 = 5600 MT/s × 8 B = **44.8 GB/s**。
- 实测最高持续带宽：**25.2 GB/s（Copy，约理论值 56%）**；Triad **21.4 GB/s（约 48%）**。
- 结论（用于 Roofline）：本机带宽天花板取实测 **≈25.2 GB/s（乐观）/ 21.4 GB/s（Triad，保守）**，明显低于理论值，符合单通道 + 笔记本功耗管理的预期；报告以实测值画天花板，并注明测量条件。

## 备注

- 自检：`bw_stream --self-test` 输出 `SELF-TEST PASS`（a=15, b=3, c=4 的手算校验）。
- 正式 Roofline 图中的带宽天花板采用本次实测值；若后续调整电源模式或重跑，以新记录的 JSON 为准并更新本文件。
- 计算峰值（FMA）天花板已由 `tools/cpu_peak` 实测补齐，见 `logs/peak-a.md`（AVX2 单线程 70.4 Gflops、24 线程约 0.91 Tflops；Roofline 拐点约 36–43 flop/byte）。
