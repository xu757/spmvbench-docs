# 内核汇编指令核验（L0–L4 的 ISA 事实）

- 采集时间：2026-12-25 01:05（UTC+8）
- 工具链：WinLibs GCC 16.2.0（`x86_64-ucrt-posix-seh`，`-march=native` 识别为 Raptor Lake，含 AVX2/FMA，无 AVX-512）
- 目的：用 `objdump -d` 统计各目标文件实际生成的 SIMD 指令，确认「层级到底改了什么」不是靠编译参数猜测，而是有汇编证据；供报告 §5.1/§5.2 归因引用。

## 复现命令（在核心仓库根目录，Git Bash）

```bash
gcc -std=c11 -Iinclude -O2 -c src/csr_baseline.c -o /tmp/l0.o
gcc -std=c11 -Iinclude -O3 -march=native -funroll-loops -c src/spmv_l1.c -o /tmp/l1.o
gcc -std=c11 -Iinclude -O3 -march=native -mavx2 -mfma -c src/spmv_l2.c -o /tmp/l2.o
# L3 / ELL / SELL / BCSR 复用 mingw32-make 已生成的 build/*.o
for o in /tmp/l0.o /tmp/l1.o /tmp/l2.o build/spmv_l3.o build/format_ell.o build/format_sell.o build/format_bcsr.o; do
  echo "== $o"
  objdump -d "$o" | grep -oE "vgather[a-z]+|vfmadd[0-9]+(pd|sd)|vaddpd|vmulpd|vaddsd|vmulsd|addsd|mulsd|addpd|mulpd" | sort | uniq -c
done
```

## 指令统计（2026-12-25 实测）

| 目标文件（编译参数） | 统计结果（指令 × 条数） | 判读 |
|---|---|---|
| `csr_baseline.o`（`-O2`） | `addsd`×1、`mulsd`×1 | **纯标量**，确认为 L0 基线 |
| `spmv_l1.o`（`-O3 -march=native -funroll-loops`） | `vaddpd`×8、`vmulpd`×8、`vaddsd`×6、`vmulsd`×3 | 无 gather、无 256-bit/FMA；GCC 只把 4 路累加的**加法/乘法**做了 128-bit SLP 打包（2 个 `double`/指令），间接访存仍是逐元素标量加载 |
| `spmv_l2.o`（`-O3 -march=native -mavx2 -mfma`） | `vgatherdpd`×3、`vfmadd231pd`×3、`vaddpd`×1、`vmulsd`×3、`vaddsd`×6 | **真 AVX2 gather + FMA**（256-bit）；尾部标量收尾 |
| `spmv_l3.o`（`-O3 -march=native -funroll-loops -fopenmp`） | 与 L1 相同：`vaddpd`×8、`vmulpd`×8、`vaddsd`×6、`vmulsd`×3 | 行内核与 L1 同码；多核来自 OpenMP 线程切分，不含 gather |
| `format_ell.o`（`-O3 -march=native -funroll-loops`） | `vgatherdpd`×15、`vfmadd132pd`×15、`vaddsd`×3、`vmulsd`×3 | 列主序布局下沿行方向显式 AVX2 gather + FMA；尾部标量 |
| `format_sell.o`（`-O3 -march=native -funroll-loops`） | `vgatherdpd`×15、`vfmadd132pd`×15、`vaddsd`×3、`vmulsd`×3 | 与 ELL 同构（每片内 `C` 行连续），显式 AVX2 gather + FMA；不足 4 行的尾片标量 |
| `format_bcsr.o`（`-O3 -march=native -funroll-loops`） | `vaddpd`×16、`vmulpd`×16、`vaddsd`×43、`vmulsd`×29 | **仅 128-bit SLP**，无 gather、无 FMA：源码无 intrinsics，`-std=c11` 下 GCC 默认 `-ffp-contract=off` 不做乘加合并，自动向量化选 128-bit 宽 |

## 结论（写入报告 §5）

1. **L0 vs L1 的变量是编译优化与标量 ILP，不是 SIMD 宽度**：L1 虽带 `-march=native`，GCC 没有对间接索引循环做 gather 向量化（`-fopt-info-vec` 报 `not vectorized: no vectype for stmt: *_60`），只做了 128-bit SLP；因此 L1 相对 L0 的差异应归因于 `-O3` 指令调度、去别名（`restrict`）和 4 路独立累加器。
2. **L2 才是真正的 AVX2/FMA 层**：`vgatherdpd` + `vfmadd231pd`。对 L2 的归因必须围绕 gather 的吞吐/延迟代价讨论，而不是“FMA 算得更快”——Roofline 已表明 $AI\approx0.15$ 时计算吞吐不是瓶颈。
3. **ELL/SELL 与 L2 同属“gather + FMA”，差别在数据布局与填充**：ELL/SELL 的 `val`/`colidx` 沿行方向连续存放（slot 主序），L2 的 CSR 沿行内连续但跨行跳转；因此格式对比的机制差异是布局、填充和转换开销。
4. **BCSR 目前是纯自动向量化实现，且不含 FMA**：其潜在收益只来自块内复用 `x[col]` 与减少寻址；若报告结论中出现 BCSR 负优化，原因除了填充还有“未用 256-bit FMA/gather”这一实现限制，需在局限中如实写明。若时间允许，改进方向是给 BCSR 内核手写 AVX2 广播+FMA（每个 `x[col]` 广播到 4 行累加器），但不在当前主计划内。
