# 附录 A：复现、校验与持续集成手册

> 本附录配合正文 §3.2、§5.4，给出“从干净仓库到全部表格/图”的可执行步骤、自动校验门禁与排错说明；不改变正文任何数值。全部命令在核心仓库 `spmvbench/` 根目录执行（`spmvbench/` 与 `spmvbench-docs/` 须为兄弟目录）。

## A.1 环境与依赖

| 项 | 正式测量机（A 笔记本） | 验证环境（B Linux） |
|---|---|---|
| 系统 / 架构 | Windows 11 x86_64 | Ubuntu 22.04 容器（Linux 6.6） |
| CPU | i7-14650HX 16C24T | AMD EPYC 9K65 5 vCPU |
| 编译器 | GCC 16.2.0（WinLibs MinGW-w64） | GCC 13.3.0 |
| Make | GNU Make 4.4.1（`mingw32-make`） | GNU Make 4.3（`make`） |
| Python | 3.13.14 | 3.11.1 |
| Python 依赖 | 标准库；绘图需 `matplotlib`、`numpy` | 同左（3.10.9 / 2.3.5） |

- 三个数据/绘图脚本（`gen_matrix.py`、`bench.py`、`plot_results.py`）只依赖 Python ≥ 3.9 标准库；仅 `plot_results.py` 需要 `matplotlib` 与 `numpy`。
- 驱动与测试由 C 源码构建，需 GCC（含 OpenMP）与 Make；Windows 下 `make` 对应 `mingw32-make`。
- 详细环境快照见 `logs/env-a.md`（正式机）与 `logs/env-b.md`（验证机）。

## A.2 一条命令复现

```powershell
# 正式机（Windows）：构建 + 生成 + 测量 + 绘图 + 校验
python scripts\run_all.py --build --stream-gbs 25.226 --peak-gflops 913.8 --log run_all.log

# Linux 验证机（自动给 make 追加 COMMON="-std=gnu11 ..."）
python3 scripts/run_all.py --build --stream-gbs 25.226 --peak-gflops 913.8
```

`run_all.py` 依次执行 `build → gen → bench → plot → verify`，任一步失败立即停止并返回非零退出码；`--list` 只打印将执行的命令，便于核对参数。常用选项：

| 选项 | 含义 |
|---|---|
| `--build` / 默认不构建 | 先跑 `make check`（C 内核、驱动、测试、微基准确认） |
| `--quick` | 冒烟：仅 M1/M4、`repeat=5`，输出到 `<results>/quick/` 与 `<figures>/quick/`，不覆盖正式数据 |
| `--skip-gen` / `--skip-bench` / `--skip-plot` / `--skip-verify` | 按需跳过已完成的阶段（如只重绘三图） |
| `--data` / `--results` / `--figures` / `--driver` | 改输入、输出、驱动路径 |
| `--seed`、`--warmup`、`--repeat`、`--batch`、`--l3-threads`、`--timeout` | 透传生成/测量参数 |
| `--stream-gbs`、`--peak-gflops`、`--dpi`、`--log-y` | 透传绘图参数（屋顶线与分辨率） |
| `--log FILE` | 把各阶段完整输出同时写入日志文件 |

## A.3 分步命令与实测耗时（正式机）

| 步骤 | 命令 | 耗时 | 产物 |
|---|---|---|---|
| 0 构建 + 自检 | `mingw32-make check` | 约 2–5 s（含全量编译） | 内核/驱动/测试/微基准 |
| 1 生成矩阵 | `python scripts\gen_matrix.py --out ..\spmvbench-docs\data --seed 20261224` | 35.5 s | 5 个 `.mtx`（约 304 MB，不入库）+ `manifest.json` |
| 2 全网格测量 | `python scripts\bench.py --driver tools\spmv_driver.exe --data ..\spmvbench-docs\data --out ..\spmvbench-docs\results\raw.csv --warmup 5 --repeat 30 --batch 10` | 108.8 s | `results/raw.csv`、`summary.csv`（55 行，55 ok / 0 error） |
| 3 绘图 | `python scripts\plot_results.py --raw ..\spmvbench-docs\results\raw.csv --out ..\spmvbench-docs\figures --stream-gbs 25.226 --peak-gflops 913.8` | 2.7 s | `fig_speedup.png`、`fig_scaling.png`、`fig_roofline.png` |
| 4 数据校验 | `python scripts\verify_results.py --data ..\spmvbench-docs\data --results ..\spmvbench-docs\results --figures ..\spmvbench-docs\figures` | 约 0.3 s（跳过哈希）/ 约 4 s（含 291 MB SHA-256） | 终端报告，退出码 0/1 |
| 5 附录数据表 | `python scripts\export_tables.py --raw ..\spmvbench-docs\results\raw.csv --out ..\spmvbench-docs\report\appendix_data.md` | < 0.2 s | `report/appendix_data.md`（附录 B） |
| 6 脚本单测 | `python -m unittest discover -s scripts/tests -v` | 约 3.2 s（7 个用例） | 终端 OK / 失败列表 |

完整流水线（含上述全部）在一台已装好工具链的机器上约 2.5 分钟。`--batch 10` 的语义见 `logs/bench-a.md`：每个计时样本内连续执行 10 次核函数，`median_ms`/`p95_ms` 为除以 10 后的单次调用耗时，用于摊薄 Windows 后台调度抖动。

## A.4 数据一致性门禁（`scripts/verify_results.py`）

该脚本**不调用也不导入** `bench.py` 的实现，独立重算并对照 `manifest.json`、`raw.csv`、`summary.csv` 与图片文件；当前正式数据结果：

```text
checked: 5 matrices, raw rows=55 (ok=55, error=0), summary rows=55, max_rel_err=1.117e-15
RESULT: PASS (0 error(s), 0 warning(s))
```

检查项与口径：

| 对象 | 检查内容 | 容差 / 判定 |
|---|---|---|
| `manifest.json` | 必需字段；`bytes_est = 12·nnz + 8·(n+1) + 8·m + 8·n`；`fill_ratio_pct = 100·nnz/(n·m)`；`min≤median≤max` 行长；`sha256` 为 64 位十六进制 | 精确；密度容差 `max(1e-4, 1e-3·密度)` |
| `.mtx` | 存在时逐个重算 SHA-256 与 manifest 比对（`--no-hash` 可跳过） | 必须完全一致 |
| `raw.csv` | 首行注释 `# timestamp=… driver=…`；19 列列头与顺序；每矩阵 11 配置齐全且无重复键；`n/m/nnz` = manifest；`status ∈ {ok,error}` | 精确 |
| `raw.csv` 数值 | `median_ms/p95_ms/bytes_moved > 0`；`std_rel_pct ≥ 0`；`max_rel_err ≤ 1e-12`（`--max-err` 可调）；`gflops = 2·nnz/(median_ms·1e6)`；`bw_gbs = bytes_moved/(median_ms·1e6)`；非 L4 配置 `convert_ms=0` 且 `fill_ratio_pct=100.0`，L4 填充率 >0 | 相对容差 0.1% |
| `summary.csv` | 行数与 raw 一致、逐键对应；`time_s = median_ms·repeat/1000`；`speedup = median_ms(L0,1T)/median_ms`；错误行列必须为空 | 时间 ≤ 1e-6 s；speedup ≤ 6e-5 |
| `figures/`（`--figures`） | 三张 PNG 存在、为合法 PNG、体积 >10 KB、不早于数据集 1 天以上 | 否则 error / warning |

退出码 0 表示全部通过、1 表示有错误；`--json report.json` 输出机器可读结果；`--partial` 供 `run_all.py --quick` 的子集网格使用。

## A.5 脚本单元测试与 CI

- **单元测试**（`scripts/tests/test_scripts.py`，标准库 `unittest`，7 个用例约 3.2 s）：
  ① `gen_matrix.py --only M1` 两次生成字节级一致、manifest 字段与头部正确；
  ② 假驱动注入下 `bench.py` 22 行（含 1 行 `error`）、`summary.csv` 的 `speedup`/`time_s` 正确；
  ③ `plot_results.py` 输出三张合法 PNG；
  ④ `verify_results.py` 对干净数据 PASS，且能抓出 `speedup` 与 `gflops` 篡改；
  ⑤ `run_all.py --list` 输出五阶段计划；
  ⑥ `run_all.py --quick` 端到端（bench→plot→verify）通过；
  ⑦ `export_tables.py` 幂等（两次输出完全相同）。
  测试不依赖真实 `.mtx` 与正式 CSV；POSIX 环境运行假驱动用例，Windows 自动跳过。
- **持续集成**（配置模板 `scripts/ci-workflow.yml`；复制到 `.github/workflows/ci.yml` 并经有 `workflow` 权限的账号提交后，每次 push / PR 自动执行；以下三步也可本地逐条照跑。课程仓库提交所用 token 无 `workflow` 权限，故以模板形式入库）：
  1. `make check COMMON="-std=gnu11 -Wall -Wextra -Iinclude"`（C 内建自检）；
  2. `python -m unittest discover -s scripts/tests -v`（脚本单测）；
  3. 浅克隆资料仓库后执行 `verify_results.py --no-hash`（数据自洽门禁）。
  即“能构建、脚本能跑、数据自洽”三道门禁在每次提交上自动重验。

## A.6 跨平台复现验证（摘要）

B 在 Linux 验证容器（`logs/env-b.md`）用同一套矩阵、同一协议完整重跑了 55 次测量（79.6 s，55 ok / 0 error），独立数据集与对比见 `results/validation_b/` 与 `logs/repro-b.md`：

- **不变量完全一致**：5 个 `.mtx` 的 SHA-256、`n/m/nnz`、15 个 L4 的 `fill_ratio_pct`、最大 `max_rel_err`（1.117e-15）、错误行数（0）；
- **时间类指标随硬件变化**：Linux 5 vCPU 的 L3 最佳线程为 4（M2 为 8/16 持平），A 笔记本 16C 为 8；L4 排序总体稳定、接近 1× 的边界项翻转。这正好印证正文“所有正式数值来自同一测量机、超过物理核数后收益消失”的口径。

## A.7 常见问题

| 现象 | 原因与处理 |
|---|---|
| Linux 下 `make check` 报 `clock_gettime` 未声明 | `Makefile` 的 `COMMON` 为 `-std=c11`，glibc 需要 POSIX 宏；用 `make check COMMON="-std=gnu11 -Wall -Wextra -Iinclude"`（`run_all.py --build` 已自动处理），Windows MinGW 不受影响 |
| `bench.py` 报 `no driver found` | 先构建：`make driver`（或直接 `run_all.py --build`）；或 `--driver` 指定路径 |
| `bench.py` 报缺少矩阵 | 先运行 `gen_matrix.py --out ../spmvbench-docs/data`（`.mtx` 不入库，需本地生成；约 35 s，哈希与 manifest 一致） |
| Windows 运行驱动报缺 `libgomp-1.dll` / `libwinpthread-1.dll` | 将 WinLibs `mingw64\bin` 加入 PATH 后重开终端 |
| `plot_results.py` 报 `No module named matplotlib` | `python -m pip install matplotlib numpy` |
| 直接跑 `plot_results.py` 未传 `--stream-gbs` | 脚本以“最高实测 L3 带宽”近似内存屋顶并在图注标注；正式图应显式传 `25.226` 与 `913.8` |
| `verify_results.py` 报 `figure older than raw.csv` | 仅 warning（Git 检出会重排 mtime，1 天内的差异忽略）；确认图确实由当前 raw 重绘即可 |
| `verify_results.py` 报 speedup/gflops 不符 | 通常说明 `raw.csv` 与 `summary.csv` 不是同一批生成，重新运行 `bench.py` 或 `run_all.py`，不要手改 CSV |

## A.8 与评分项的对应

| 评分项 | 本附录对应的可验证材料 |
|---|---|
| 代码质量与可复现（30%） | 一条命令流水线 `run_all.py`；独立校验门禁 `verify_results.py`；7 个脚本单测；GitHub Actions CI 模板 `scripts/ci-workflow.yml`；跨平台复现记录 `logs/repro-b.md` 与 `results/validation_b/`；附录 B 数据表由脚本生成 |
| 优化效果（35%） | 所有加速比/带宽/Roofline 数值可经 `run_all.py` 重新产出，且 `verify_results.py` 保证 CSV 自洽（正文表 4-1～4-5） |
| 项目报告（25%） | 正文 §3.2、§5.4 与本附录、附录 B 构成“方法—数据—复现”闭环 |
| 提交规范（10%） | 两仓提交历史、`scripts/README.md`、`docs/contributions.md`、`logs/repro-b.md` |
