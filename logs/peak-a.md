# 双精度 FMA 计算峰值实测（Roofline 计算天花板）

- 采集时间：2026-12-25 00:55（UTC+8）
- 测量机：角色 A 笔记本（Lenovo 83DG，i7-14650HX，16C24T 8P+8E，见 `env-a.md`）
- 工具：核心仓库 `tools/cpu_peak.c`（v1.0.0，`-O3 -march=native -mfma -funroll-loops -fopenmp`）
- 口径：无数组访存的纯寄存器 FMA 链，8 条独立累加链（标量 8 个 `double` / AVX2 8 个 `ymm`）；`gflops = 2 × FMA 次数 / median_ms`；每内核预热后取中位数，`std_pct` 为样本相对标准差。结果经 `volatile` sink 累加防消除；`--self-test` 手算校验通过（标量 8×iter、AVX2 32×iter、多线程 32×iter×T）。

## 原始输出（JSON 行）

```json
{"bench":"cpu_peak","version":"1.0.0","id":"peak","iter":8388608,"warmup":2,"repeat":10,"threads":24,"scalar_st_ms":7.580750,"scalar_st_gflops":17.705,"scalar_st_std_pct":3.993,"avx2_st_ms":7.558650,"avx2_st_gflops":71.027,"avx2_st_std_pct":2.171,"avx2_mt_ms":14.826050,"avx2_mt_gflops":869.072,"avx2_mt_std_pct":8.774,"status":"ok"}
{"bench":"cpu_peak","version":"1.0.0","id":"peak_r30","iter":8388608,"warmup":5,"repeat":30,"threads":24,"scalar_st_ms":7.800050,"scalar_st_gflops":17.207,"scalar_st_std_pct":2.734,"avx2_st_ms":7.763250,"avx2_st_gflops":69.155,"avx2_st_std_pct":2.228,"avx2_mt_ms":14.100850,"avx2_mt_gflops":913.768,"avx2_mt_std_pct":10.879,"status":"ok"}
{"bench":"cpu_peak","version":"1.0.0","id":"peak_t16","iter":8388608,"warmup":5,"repeat":20,"threads":16,"scalar_st_ms":7.560700,"scalar_st_gflops":17.752,"scalar_st_std_pct":2.378,"avx2_st_ms":7.621350,"avx2_st_gflops":70.443,"avx2_st_std_pct":1.881,"avx2_mt_ms":12.060400,"avx2_mt_gflops":712.243,"avx2_mt_std_pct":6.065,"status":"ok"}
{"bench":"cpu_peak","version":"1.0.0","id":"peak_t08","iter":8388608,"warmup":5,"repeat":20,"threads":8,"scalar_st_ms":7.561800,"scalar_st_gflops":17.749,"scalar_st_std_pct":2.401,"avx2_st_ms":7.574350,"avx2_st_gflops":70.880,"avx2_st_std_pct":3.727,"avx2_mt_ms":10.110000,"avx2_mt_gflops":424.824,"avx2_mt_std_pct":13.598,"status":"ok"}
{"bench":"cpu_peak","version":"1.0.0","id":"peak_iter24","iter":16777216,"warmup":3,"repeat":12,"threads":24,"scalar_st_ms":15.163450,"scalar_st_gflops":17.703,"scalar_st_std_pct":1.164,"avx2_st_ms":15.428600,"avx2_st_gflops":69.594,"avx2_st_std_pct":1.961,"avx2_mt_ms":30.330250,"avx2_mt_gflops":849.640,"avx2_mt_std_pct":7.337,"status":"ok"}
{"bench":"cpu_peak","version":"1.0.0","id":"peak_iter24_b","iter":16777216,"warmup":3,"repeat":12,"threads":24,"scalar_st_ms":15.024000,"scalar_st_gflops":17.867,"scalar_st_std_pct":0.777,"avx2_st_ms":15.185500,"avx2_st_gflops":70.708,"avx2_st_std_pct":0.721,"avx2_mt_ms":26.496000,"avx2_mt_gflops":972.592,"avx2_mt_std_pct":8.295,"status":"ok"}
```

## 汇总（取多次运行的代表值）

| 微内核 | 线程 | 代表值 (Gflops) | 多次范围 | std | 说明 |
|---|---|---|---|---|---|
| 标量双精度 FMA | 1 | **17.7** | 17.2–17.9 | 0.8–4.0% | 单条 `vfmadd`，8 链已吃满发射率 |
| AVX2 4 路 FMA | 1 | **70.4** | 69.2–71.0 | 0.7–3.7% | 恰为标量 4 倍，说明单线程受同一 FMA 发射率限制、与向量宽度线性缩放 |
| AVX2 4 路 FMA | 8 | 425 | — | 13.6% | 8 线程 ≈ 6.0× 单线程 |
| AVX2 4 路 FMA | 16 | 712 | — | 6.1% | 16 线程 ≈ 10.1× 单线程 |
| AVX2 4 路 FMA | 24（全部逻辑核） | **约 0.91 Tflops** | 850–973 | 7.3–10.9% | ≈ 12.9× 单线程；含 8P 超线程 + 8E，多线程方差来自系统调度与功耗管理 |

- 标量 17.7 Gflops 与 AVX2 单线程 70.4 Gflops 的比例为 1:4.0，符合“FMA 指令发射率相同、AVX2 每条指令 4 个 `double`”的预期；单链 FMA 延迟（约 4 周期）被 8 条独立累加链完全掩盖。
- 多线程 24 线程的绝对上限存在 7–11% 抖动（Windows 调度、后台进程、P/E 核频率差），报告取 **约 0.91 Tflops（区间 0.85–0.97）** 作为计算天花板并注明口径为 24 逻辑线程全开；若只依赖 16 个 P 核超线程则为 0.71 Tflops。

## Roofline 拐点（Ridge Point）

- 拐点 = 计算峰值 / 带宽天花板：
  - 乐观（Copy 25.226 GB/s）：913 / 25.226 ≈ **36 flop/byte**；
  - 保守（Triad 21.398 GB/s）：913 / 21.398 ≈ **43 flop/byte**。
- SpMV CSR 的算术强度 `AI = 2·nnz / (12·nnz + 8(n+1) + 8m + 8n)`：当 `n=m`、每行约 10 个非零元时 `AI ≈ 0.15 flop/byte`，**比拐点低约 240 倍**，深处于带宽受限区左侧。
- 因此本机 SpMV 的带宽受限性能上限为 `25.2 × 0.15 ≈ 3.8 Gflops`（乐观）～ `21.4 × 0.15 ≈ 3.2 Gflops`（保守）；任何只提高浮点吞吐（如用上 AVX2/FMA）而不减少访存字节或提升局部性的改动，都不会突破这一上限。这与 `report/draft_a.md` 第 2.1 节的推导一致，微基准把其中“计算峰值待补充”一项补齐。

## 备注

- 自检：`cpu_peak --self-test` 输出 `SELF-TEST PASS`，并已接入 `make check`。
- 复现命令（核心仓库目录，~1 秒）：

```powershell
.\tools\cpu_peak.exe --iter 8388608 --warmup 5 --repeat 30 --id peak_r30
```

- 该微基准只测执行单元吞吐，不含访存；它是 Roofline 计算天花板的理想上界，正式报告不使用它计算加速比，仅用于画 Roofline 斜线/水平线并论证“带宽受限”。
