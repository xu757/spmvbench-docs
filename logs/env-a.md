# 测量机环境快照（角色 A 笔记本，统一测量机）

采集时间：2026-12-25 00:10（UTC+8）

## 硬件

| 项 | 值 |
|---|---|
| 机型 | LENOVO 83DG |
| CPU | Intel Core i7-14650HX，16 核 24 线程（8 P 核 + 8 E 核） |
| 缓存 | L2 24 MB，L3 30 MB |
| 指令集 | 支持 AVX2 / FMA；**不支持 AVX-512**（SIMD 按 256 位、4×double 设计） |
| 内存 | 16 GB DDR5-5600 单条（Samsung），单通道理论带宽 44.8 GB/s；STREAM 实测 Copy 25.2 GB/s、Triad 21.4 GB/s（见 `stream-a.md`） |
| 核显 | Intel UHD Graphics（本项目不使用 GPU） |
| 操作系统 | Windows 11 家庭版 中文版（build 26300） |

## 工具链

| 工具 | 版本 / 来源 |
|---|---|
| GCC | 16.2.0（WinLibs MinGW-w64 x86_64-ucrt-posix-seh, r3） |
| GNU Make | 4.4.1（`mingw32-make`，随 WinLibs 提供） |
| Python | 3.13.0 |
| Git | 2.50.1.windows.1 |

## 编译参数（按翻译单元隔离，支撑消融实验）

| 内核 | 编译参数 |
|---|---|
| L0 基线 `src/csr_baseline.c` | `-O2`（固定为加速比基准，不随主开关变化） |
| L1 `src/spmv_l1.c` | `-O3 -march=native -funroll-loops` |
| L2 `src/spmv_l2.c` | `-O3 -march=native -mavx2 -mfma` |
| L3 `src/spmv_l3.c` | `-O3 -march=native -funroll-loops -fopenmp` |
| L4 ELL / SELL-C / BCSR | `-O3 -march=native -mavx2 -mfma -funroll-loops` |
| 驱动 `tools/spmv_driver.c` | `-O2` |

## 测量约定

- 全部正式数据固定在**本机**采集（同一 CPU、内存、系统与工具链）。
- `spmv_driver` 支持 `--warmup` 次预热与 `--repeat` 次正式计时，报告 `median_ms`、`p95_ms`、`std_rel_pct`。
- 正确性门禁：以 L0 结果为参考，`max_rel_err ≤ 1e-12` 才计入有效数据。
- `bytes_moved` 按各配置实际存储流量口径计算（详见核心仓库 `README.additions.md`）。
- 线程数：L0/L1/L2/ELL/SELL/BCSR 为单线程；L3 取 1、2、4、8、16。
- 独占运行：测量期间不运行其他重负载程序；不锁频/不绑核，以中位数降低抖动影响。

## 待补

- [x] STREAM 实测内存带宽（Roofline 带宽天花板）：`logs/stream-a.md`，Copy 25.2 GB/s / Triad 21.4 GB/s
- [ ] 计算峰值（FMA）天花板估算
- [ ] 角色 B 自身机器的环境（若 B 在自机跑脚本；`logs/env-b.md`）
