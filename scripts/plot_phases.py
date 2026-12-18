#!/usr/bin/env python3
"""Draws where the time of an MPI version goes, for the report (needs matplotlib).

    python3 scripts/plot_phases.py results/summary.csv ia 10000 phases.png

The phase times are those of the slowest process. The last segment is what is left
of the official time: gathering C, and the waits that overlap no other phase.
"""
import csv
import sys

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["font.family"] = ["Arial", "DejaVu Sans"]  # Arial is the font of the report
import matplotlib.pyplot as plt

INK, MUTED = "#191919", "#666666"
PHASES = [("Distribuição de A e B", "#f47230"), ("Cálculo", "#257de0"),
          ("Reunião de C e espera", "#00b894")]
MIN_PROCESSES = 10  # below this the computation hides everything else


def comma(value):
    return f"{value:.1f}".replace(".", ",")


def read_bars(path, version, n):
    with open(path, newline="") as file:
        rows = [row for row in csv.DictReader(file)
                if row["version"] == version and row["n"] == n
                and int(row["cores"]) >= MIN_PROCESSES]
    bars = []
    for row in sorted(rows, key=lambda r: (int(r["nodes"]), int(r["cores"]))):
        total, distribute, compute = (float(row[name]) for name in
                                      ("mean_s", "distribute_s", "compute_s"))
        nodes = "1 nó" if row["nodes"] == "1" else f"{row['nodes']} nós"
        bars.append((f"{row['cores']} processos, {nodes}", total,
                     (distribute, compute, total - distribute - compute)))
    return bars


def draw(bars, output):
    fig, ax = plt.subplots(figsize=(6.3, 2.7), dpi=300)
    for y, (_, total, parts) in enumerate(bars):
        left = 0
        for value, (_, color) in zip(parts, PHASES):
            ax.barh(y, value, left=left, height=0.55, color=color,
                    edgecolor="white", linewidth=1)
            if value > 0.07 * max(bar[1] for bar in bars):
                ax.text(left + value / 2, y, comma(value), ha="center", va="center",
                        color="white", fontsize=8.5, fontweight="bold")
            left += value
        ax.text(total + 0.5, y, f"{comma(total)} s", va="center", color=INK, fontsize=9)
    ax.set_yticks(range(len(bars)), [bar[0] for bar in bars], color=INK, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.1 * max(bar[1] for bar in bars))
    ax.set_xlabel("Tempo (s)", color=MUTED, fontsize=9)
    ax.tick_params(axis="x", colors=MUTED, labelsize=8.5, length=0)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#e5e5e5", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right", "bottom", "left"):
        ax.spines[side].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=color) for _, color in PHASES]
    ax.legend(handles, [name for name, _ in PHASES], loc="lower center",
              bbox_to_anchor=(0.4, 1.0), ncol=3, frameon=False, fontsize=8.5,
              handlelength=1, handleheight=1, labelcolor=INK)
    fig.savefig(output, bbox_inches="tight")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(f"usage: {sys.argv[0]} <summary.csv> <version> <n> <output.png>")
    bars = read_bars(*sys.argv[1:4])
    if not bars:
        sys.exit("error: no results for this version and size")
    draw(bars, sys.argv[4])
