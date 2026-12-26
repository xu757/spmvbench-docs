# -*- coding: utf-8 -*-
"""Draw the system architecture / evaluation data-flow diagram for the final report.
Output: spmvbench-docs/figures/fig_system.png (English labels inside figure).
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

fig, ax = plt.subplots(figsize=(14.2, 8.0), dpi=200)
ax.set_xlim(0, 100)
ax.set_ylim(0, 100)
ax.axis("off")

C_BOX = "#eef3fb"
C_DRV = "#dbe8f7"
C_OUT = "#eaf5ea"
C_MB = "#fdf3df"
C_GATE = "#f5eef7"
C_EDGE = "#33475b"

def box(x, y, w, h, title, body="", fc=C_BOX, fs=9.0, tfs=10.0, ec=C_EDGE, lw=1.2):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=1.2",
                       linewidth=lw, edgecolor=ec, facecolor=fc)
    ax.add_patch(p)
    if body:
        ax.text(x + w / 2, y + h - 2.6, title, ha="center", va="top", fontsize=tfs, fontweight="bold")
        ax.text(x + w / 2, y + h - 6.4, body, ha="center", va="top", fontsize=fs)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=tfs,
                fontweight="bold")

def arrow(p1, p2, color="#33475b", style="-|>", lw=1.6, ls="-"):
    ax.annotate("", xy=p2, xytext=p1,
                arrowprops=dict(arrowstyle=style, color=color, lw=lw, linestyle=ls,
                                shrinkA=1, shrinkB=1))

# ---------- title ----------
ax.text(50, 97.5, "SpMVBench: layered kernels, driver and evaluation data flow",
        ha="center", va="center", fontsize=14, fontweight="bold")

# ---------- left: inputs ----------
box(1, 62, 21, 26, "Test inputs (generated)",
    "M1-M5 .mtx\n(Matrix Market, 1-based)\nseed 20261224\n\n"
    "scripts/gen_matrix.py\n-> data/*.mtx + manifest.json\n(sha256, seed, spec)",
    fc=C_BOX)

# ---------- middle: C kernels ----------
box(27, 38.5, 25, 49.5, "C kernels: one TU per layer",
    "L0  csr_baseline.c  (-O2, scalar baseline)\n"
    "L1  spmv_l1.c  (-O3 -march=native, 4 acc.)\n"
    "L2  spmv_l2.c  (AVX2 gather + FMA)\n"
    "L3  spmv_l3.c  (OpenMP, nnz-prefix split)\n"
    "L4  format_ell.c / format_sell.c\n"
    "     format_bcsr.c  (single-thread)\n\n"
    "isolated compile flags per layer",
    fc=C_BOX, fs=8.6)

# ---------- driver ----------
box(27, 17, 25, 16.5, "tools/spmv_driver (v0.3.0)",
    "CLI: --mtx --config --threads\n"
    "--warmup 5 --repeat 30 --batch 10\n"
    "-> one-line JSON per run\n"
    "(median_ms, p95_ms, std, err, ...)",
    fc=C_DRV, fs=8.6, tfs=9.6)

# ---------- top-right: bench + outputs ----------
box(56, 62, 20, 26, "scripts/bench.py",
    "grid: 5 matrices x 11 configs\n= 55 runs\n"
    "parses JSON, writes CSV\n"
    "checks nnz vs manifest",
    fc=C_OUT, fs=8.8)

box(80, 66, 19, 22, "Results (in docs repo)",
    "results/raw.csv\n 55 rows x 19 cols\nresults/summary.csv\n speedup = L0 / t_X",
    fc=C_OUT, fs=8.8)

box(80, 41, 19, 20, "scripts/plot_results.py",
    "reads raw.csv only\nspeedup / scaling / roofline\n"
    "+ report tables",
    fc=C_OUT, fs=8.8)

# ---------- microbenchmarks ----------
box(55, 17, 23, 17.5, "Roofline roofs (measured)",
    "tools/bw_stream:\n Copy 25.226 / Triad 21.398 GB/s\n"
    "tools/cpu_peak:\n 17.7 / 70.4 / 913.8 GFLOP/s",
    fc=C_MB, fs=8.4, tfs=9.6)

box(81.5, 17, 17.5, 17.5, "figures/",
    "fig_speedup.png\nfig_scaling.png\nfig_roofline.png\nfig_system.png",
    fc=C_OUT, fs=8.8)

# ---------- bottom: correctness gate ----------
box(1, 2.0, 98, 10.5, "Correctness / reproducibility gate (mingw32-make check)",
    "test_kernels (hand-checked 4x4 + 70x50 structured matrix)   |   "
    "test_edge_cases (24 checks: empty, 1x1, skew, dup cols, filler caps)   |   "
    "self-tests PASS   |   max_rel_err <= 1e-12 in driver   |   55/55 status ok",
    fc=C_GATE, fs=7.8, tfs=9.6)

# ---------- arrows ----------
# inputs -> driver
ax.plot([11.5, 11.5], [61.8, 25.5], color="#33475b", lw=1.6)
arrow((11.5, 25.5), (26.8, 25.5), lw=1.6)
# kernels -> driver (driver invokes kernels)
arrow((39.5, 38.2), (39.5, 33.8), lw=1.8, style="<|-|>")

# driver -> bench (via right-up route)
ax.plot([52.2, 54.0], [25.5, 25.5], color="#33475b", lw=1.6)
ax.plot([54.0, 54.0], [25.5, 75.0], color="#33475b", lw=1.6)
arrow((54.0, 75.0), (55.8, 75.0), lw=1.6)

# bench -> results
arrow((76.3, 75.0), (79.7, 75.0), lw=1.7)

# results -> plot_results
arrow((89.5, 65.8), (89.5, 61.3), lw=1.7)

# microbenchmarks -> plot_results (roof parameters)
ax.plot([78.2, 79.3], [25.5, 25.5], color="#8a6d1a", lw=1.5)
ax.plot([79.3, 79.3], [25.5, 51.0], color="#8a6d1a", lw=1.5)
arrow((79.3, 51.0), (80.0, 51.0), lw=1.5, color="#8a6d1a")
ax.text(56.0, 36.2, "plot_results.py parameters:\n--stream-gbs 25.226   --peak-gflops 913.8",
        ha="left", va="bottom", fontsize=7.6, color="#6b5312")

# plot_results -> figures (down)
arrow((89.5, 40.8), (89.5, 34.7), lw=1.7)

# gate dashed connector to driver
arrow((39.5, 12.9), (39.5, 16.8), lw=1.0, ls="--", color="#6b4f7a", style="-|>")
ax.text(41.0, 13.6, "Dashed: build & test gate (make check)", fontsize=7.4,
        color="#6b4f7a", ha="left", va="center")

plt.tight_layout(pad=0.3)
out = r"C:/Users/deng/WorkBuddy/2026-12-24-17-30-50/spmvbench-docs/figures/fig_system.png"
fig.savefig(out, bbox_inches="tight", facecolor="white")
print("saved", out)
