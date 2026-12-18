#!/usr/bin/env python3
"""Draws Figures 7 to 10 of the report (needs matplotlib).

    python3 scripts/plot_report.py results/figures

The images carry no titles: the captions are in the report. The hybrid version
appears with one process per node, its fastest layout in every configuration;
Table 6 has both. The numbers come from report_numbers.py, like those of the text.
"""
import math
import os
import sys
from collections import namedtuple

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["font.family"] = ["Arial", "DejaVu Sans"]  # Arial is the font of the report
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.markers import MarkerStyle  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.path import Path  # noqa: E402
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator  # noqa: E402
from matplotlib.transforms import Bbox  # noqa: E402

import report_numbers as rn  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 16 cm, the text width of the report: inserted at that width, the text keeps its size.
WIDTH, DPI = 6.3, 300
INK, MUTED, GRID, RULE = "#191919", "#666666", "#e5e5e5", "#c2c2c2"

Version = namedtuple("Version", "key name legend color marker size")
# IA is the reference being beaten, so it recedes in gray. The two hues passed
# validate_palette.js of the dataviz skill (light mode, all pairs); the orange is
# below 3:1 on white, so the versions also differ in marker and carry direct labels.
# AVX2 and the hybrid version coincide up to 4 cores: their opposite triangles then
# make a star that shows both. Triangles fill half their box, hence the larger size.
VERSIONS = [Version("ia", "IA", "IA", "#8a8a8a", "o", 4.5),
            Version("opt", "AVX2", "AVX2", "#257de0", "v", 5.5),
            Version("hybrid", "Híbrida", "Híbrida (1 processo por nó)", "#f47230", "^", 5.5)]
# Hues no version uses, so that no color means two things in the report; the two
# phases of communication share the violet-pink side. They passed the validator too,
# and white reads better than black on all three (APCA).
PHASES = [("Distribuição de A e B", "#6a4ce2"), ("Cálculo", "#008a17"),
          ("Reunião de C e espera", "#ee7fac")]

SIZES = rn.REPORT_SIZES
CORES = {1: (1, 2, 4, 10, 20), 2: (20, 40)}  # measured on 1 and on 2 nodes
PHASES_N = 10000
PHASE_GROUPS = [(1, 20), (2, 20), (2, 40)]  # (nodes, cores) of Figure 9
REST_TOLERANCE = 0.01  # how far, as a share of the official time, the phases may exceed it
NODES_KEY = ("o", 4.5)  # marker and size of the legend key of 1 and 2 nodes, in black
GROUP_GAP = 0.6  # extra room between the bars of 1 and of 2 nodes in Figure 8
BAR_WIDTH, BAR_STEP = 0.32, 0.34
# Where a direct label may go around its point: offset in points, and the alignment
# that keeps the text off the point. The first free one wins: the right, as at the end
# of any line, then the left side, as the points of 2 nodes are to the right.
LABEL_SPOTS = [((5, 0), "left", "center"), ((-5, 5), "right", "bottom"),
               ((0, 5), "center", "bottom"), ((0, -5), "center", "top"),
               ((-5, 0), "right", "center"), ((-5, -5), "right", "top"),
               ((5, 5), "left", "bottom"), ((5, -5), "left", "top")]
LABEL_PAD = 1  # points of clearance around a direct label
SEGMENT_PAD = 3  # points of room on each side of a value written inside a bar segment


def shown_rows(configs):
    """The rows the figures show, by (version, n, nodes, cores).

    The hybrid version has two layouts for most core counts; the figures show the
    one with one process per node.
    """
    rows = {}
    for config, row in configs.items():
        if config.version == "hybrid" and not rn.one_process_per_node(config):
            continue
        key = (config.version, config.n, config.nodes, config.cores)
        if key in rows:
            raise ValueError(f"two layouts to show for {key}")
        rows[key] = row
    return rows


def phase_split(row):
    """Distribution, computation and what is left of the official time.

    What is left is gathering C and the waits that overlap no other phase. Each phase
    is that of its slowest process, so the three may add up to a little more than the
    official time: then nothing is left.
    """
    distribute, compute, total = row["distribute_s"], row["compute_s"], row["mean_s"]
    rest = total - distribute - compute
    if rest < -REST_TOLERANCE * total:
        raise ValueError(f"the phases add up to {distribute + compute:.4f} s, beyond the "
                         f"official time of {total:.4f} s")
    return distribute, compute, max(rest, 0.0)


def significant(value, digits=3):
    """The value with this many significant digits and a decimal comma: 432, 89,2, 9,91."""
    return rn.comma(value, max(digits - 1 - math.floor(math.log10(abs(value))), 0))


def nodes_name(nodes):
    return "1 nó" if nodes == 1 else f"{nodes} nós"


def comma_ticks(decimals):
    return FuncFormatter(lambda value, _: rn.comma(value, decimals))


def style(ax, grid="y"):
    ax.grid(axis=grid, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=7.5, length=0)


def reference_line(ax, y, name, x=1.0, ha="right"):
    """A dashed line across the panel, named at one end."""
    ax.axhline(y, color=MUTED, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2.5)
    ax.annotate(name, (x, y), xycoords=("axes fraction", "data"),
                xytext=(-2 if ha == "right" else 2, 1.5), textcoords="offset points",
                ha=ha, va="bottom", fontsize=7, color=MUTED)


def freeze_layout(fig):
    """Lays the figure out for good, so that labels can be measured where they will be."""
    fig.canvas.draw()
    fig.set_layout_engine("none")
    return fig.canvas.get_renderer()


def line_style(color, nodes):
    """1 node: a solid line. 2 nodes: a thin one, below."""
    return dict(color=color, linewidth=1.5 if nodes == 1 else 0.8, zorder=3 if nodes == 1 else 2)


def marker_style(color, marker, size, nodes):
    """1 node: filled markers with a white ring. 2 nodes: hollow markers.

    Markers go above every line, and those of 1 node above those of 2: where a point
    of each meets, the hollow one would hide the other.
    """
    common = dict(marker=marker, markersize=size)
    if nodes == 1:
        return dict(common, markerfacecolor=color, markeredgecolor="white",
                    markeredgewidth=0.7, zorder=5)
    return dict(common, markerfacecolor="white", markeredgecolor=color, markeredgewidth=1.0,
                zorder=4)


def glyph(label, color, marker, size, nodes):
    """A legend entry: the line and the marker together."""
    return Line2D([], [], label=label,
                  **{**line_style(color, nodes), **marker_style(color, marker, size, nodes)})


def has_marker(line):
    return line.get_marker() not in (None, "None", "")


def marker_reach(line):
    """How far, in points, the markers of a line reach from their centre, edge included."""
    marker = MarkerStyle(line.get_marker())
    outline = marker.get_path().transformed(marker.get_transform())
    return abs(outline.vertices).max() * line.get_markersize() + line.get_markeredgewidth() / 2


def occupied(ax, renderer):
    """Display boxes of the markers and texts of a panel, and display paths of its lines."""
    boxes = [text.get_window_extent(renderer) for text in ax.texts]
    paths = []
    for line in ax.lines:
        path = line.get_transform().transform_path(line.get_path())
        if line.get_linestyle() != "None":
            paths.append(path)
        if has_marker(line):
            r = marker_reach(line) * ax.figure.dpi / 72
            boxes += [Bbox.from_extents(x - r, y - r, x + r, y + r) for x, y in path.vertices]
    return boxes, paths


def passes_through(path, point, tolerance=0.5):
    """Whether one of the vertices of a display path is the point, to half a pixel."""
    return any(math.dist(vertex, point) < tolerance for vertex in path.vertices)


def crosses_to(point, box, paths):
    """Whether a line other than the point's own runs between the point and a box."""
    sight = Path([point, ((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)])
    return any(sight.intersects_path(path, filled=False) for path in paths
               if not passes_through(path, point))


def place_labels(ax, renderer, labels):
    """Writes each (x, y, text) beside its point, on the first side where it covers nothing
    and no line runs between the two, so that it cannot be read as another line's.

    A label with no such side is left out, with a warning: a misleading one is worse.
    """
    boxes, paths = occupied(ax, renderer)
    frame = ax.get_window_extent(renderer)
    pad = LABEL_PAD * ax.figure.dpi / 72
    for x, y, text in labels:
        point = ax.transData.transform((x, y))
        for offset, ha, va in LABEL_SPOTS:
            label = ax.annotate(text, (x, y), xytext=offset, textcoords="offset points",
                                ha=ha, va=va, fontsize=7, color=INK)
            box = label.get_window_extent(renderer).padded(pad)
            free = (frame.x0 <= box.x0 and box.x1 <= frame.x1 and frame.y0 <= box.y0
                    and box.y1 <= frame.y1
                    and not any(box.overlaps(other) for other in boxes)
                    and not any(path.intersects_bbox(box, filled=False) for path in paths)
                    and not crosses_to(point, box, paths))
            if free:
                boxes.append(box)
                break
            label.remove()
        else:
            print(f"warning: no room for the label {text} at ({x}, {y})", file=sys.stderr)


def draw_scaling_panel(ax, values, n, node_counts):
    """One panel: a line per version, for the given node counts, the cores on a log2 axis."""
    style(ax)
    ticks = sorted({cores for nodes in node_counts for cores in CORES[nodes]})
    # The line of IA goes below the others, as it recedes, and its markers above,
    # as the smallest: where versions meet, each marker still shows.
    for version in VERSIONS:
        for nodes in node_counts:
            ax.plot(CORES[nodes], values(version.key, n, nodes), **line_style(version.color, nodes))
    for version in reversed(VERSIONS):
        for nodes in node_counts:
            ax.plot(CORES[nodes], values(version.key, n, nodes), linestyle="none",
                    **marker_style(version.color, version.marker, version.size, nodes))
    ax.set_xscale("log", base=2)
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_major_formatter(comma_ticks(0))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xlim(ticks[0] / 1.25, ticks[-1] * 1.25)


def scaling_figure(values, ylabel):
    """Figure 10: a panel per n, a line per version, 1 and 2 nodes together.

    values(version, n, nodes) gives the values at CORES[nodes].
    """
    fig, axes = plt.subplots(1, len(SIZES), figsize=(WIDTH, 2.7), dpi=DPI, sharey=True,
                             layout="constrained")
    for ax, n in zip(axes, SIZES):
        draw_scaling_panel(ax, values, n, tuple(CORES))
        ax.set_title(f"n = {n}", loc="left", fontsize=8.5, color=INK)
    axes[0].set_ylabel(ylabel, fontsize=8.5, color=MUTED)
    fig.supxlabel("Núcleos", fontsize=8.5, color=MUTED)
    handles = [glyph(version.legend, version.color, version.marker, version.size, 1)
               for version in VERSIONS]
    handles += [glyph(nodes_name(nodes), INK, *NODES_KEY, nodes) for nodes in CORES]
    fig.legend(handles=handles, loc="outside upper center", ncol=len(handles), frameon=False,
               fontsize=8, labelcolor=INK)
    return fig, axes


def label_line_ends(fig, axes, values, text):
    """Writes the value at the end of each line of 1 node, where it has the most cores."""
    renderer = freeze_layout(fig)
    cores = CORES[1][-1]
    for ax, n in zip(axes, SIZES):
        ends = [values(version.key, n, 1)[-1] for version in VERSIONS]
        place_labels(ax, renderer, [(cores, end, text(end)) for end in ends])


def plot_speedup(rows):
    def speedups(version, n, nodes):
        return [rows[(version, n, nodes, cores)]["speedup"] for cores in CORES[nodes]]

    # Figure 7: a row of panels per node count, so 1 and 2 nodes do not mix.
    fig, grid = plt.subplots(len(CORES), len(SIZES), figsize=(WIDTH, 4.6), dpi=DPI,
                             sharey=True, layout="constrained")
    for row, nodes in zip(grid, CORES):
        for ax, n in zip(row, SIZES):
            draw_scaling_panel(ax, speedups, n, (nodes,))
            ax.set_title(f"{nodes_name(nodes)}, n = {n}", loc="left", fontsize=8.5, color=INK)
        row[0].set_ylabel("Speedup", fontsize=8.5, color=MUTED)
    grid[0][0].set_yscale("log")
    grid[0][0].set_ylim(2, 1000)
    grid[0][0].yaxis.set_major_locator(FixedLocator([2, 5, 10, 20, 50, 100, 200, 500]))
    grid[0][0].yaxis.set_major_formatter(comma_ticks(0))
    grid[0][0].yaxis.set_minor_locator(NullLocator())
    fig.supxlabel("Núcleos", fontsize=8.5, color=MUTED)
    handles = [glyph(version.legend, version.color, version.marker, version.size, 1)
               for version in VERSIONS]
    fig.legend(handles=handles, loc="outside upper center", ncol=len(handles), frameon=False,
               fontsize=8, labelcolor=INK)
    renderer = freeze_layout(fig)
    for row, nodes in zip(grid, CORES):
        cores = CORES[nodes][-1]
        for ax, n in zip(row, SIZES):
            ends = [speedups(version.key, n, nodes)[-1] for version in VERSIONS]
            place_labels(ax, renderer, [(cores, end, significant(end)) for end in ends])
    return fig


def plot_efficiency(rows):
    def efficiencies(version, n, nodes):
        t1 = rows[(version, n, 1, 1)]["mean_s"]
        return [rn.relative_efficiency(t1, rows[(version, n, nodes, cores)]["mean_s"], cores)
                for cores in CORES[nodes]]

    fig, axes = scaling_figure(efficiencies, "Eficiência relativa")
    axes[0].set_ylim(0, 1.1)
    axes[0].yaxis.set_major_locator(FixedLocator([0, 0.2, 0.4, 0.6, 0.8, 1.0]))
    axes[0].yaxis.set_major_formatter(comma_ticks(1))
    for ax in axes:
        reference_line(ax, 1, "ideal")
    label_line_ends(fig, axes, efficiencies, lambda value: rn.comma(value, 2))
    return fig


def plot_gain(rows):
    configs = [(nodes, cores) for nodes, counts in CORES.items() for cores in counts]
    xs = [i + GROUP_GAP * (nodes - 1) for i, (nodes, _) in enumerate(configs)]
    shown = VERSIONS[1:]
    fig, axes = plt.subplots(len(SIZES), 1, figsize=(WIDTH, 3.2), dpi=DPI, sharex=True,
                             sharey=True, layout="constrained")
    for ax, n in zip(axes, SIZES):
        style(ax)
        for i, version in enumerate(shown):
            shift = (i - (len(shown) - 1) / 2) * BAR_STEP
            gains = [rn.gain(rows[("ia", n, nodes, cores)]["mean_s"],
                             rows[(version.key, n, nodes, cores)]["mean_s"])
                     for nodes, cores in configs]
            bars = ax.bar([x + shift for x in xs], gains, width=BAR_WIDTH, color=version.color,
                          zorder=2)
            ax.bar_label(bars, labels=[rn.comma(gain, 2) for gain in gains], padding=1.5,
                         fontsize=6.5, color=INK)
        reference_line(ax, 1, "IA", x=0.0, ha="left")
        first_two_nodes = next(i for i, (nodes, _) in enumerate(configs) if nodes == 2)
        ax.axvline((xs[first_two_nodes - 1] + xs[first_two_nodes]) / 2, color=RULE,
                   linewidth=0.6, zorder=1)
        ax.text(0.005, 0.96, f"n = {n}", transform=ax.transAxes, ha="left", va="top",
                fontsize=8, color=INK)
    axes[0].set_ylim(0, 4.8)
    axes[0].yaxis.set_major_locator(FixedLocator([0, 1, 2, 3, 4]))
    axes[0].yaxis.set_major_formatter(comma_ticks(0))
    bottom = axes[-1]
    bottom.set_xticks(xs, labels=[str(cores) for _, cores in configs])
    bottom.set_xlim(xs[0] - 0.75, xs[-1] + 0.6)
    groups = bottom.secondary_xaxis("bottom")
    groups.set_xticks([sum(x for x, (nodes, _) in zip(xs, configs) if nodes == group)
                       / len(CORES[group]) for group in CORES],
                      labels=[nodes_name(nodes) for nodes in CORES])
    groups.tick_params(length=0, pad=13, labelsize=8, labelcolor=INK)
    groups.spines["bottom"].set_visible(False)
    groups.set_xlabel("Núcleos", fontsize=8.5, color=MUTED)
    fig.supylabel("Ganho sobre a IA", fontsize=8.5, color=MUTED)
    fig.legend(handles=[Patch(color=version.color, label=version.legend) for version in shown],
               loc="outside upper center", ncol=len(shown), frameon=False, fontsize=8,
               labelcolor=INK, handlelength=1, handleheight=1)
    return fig


def bar_name(version, row):
    if version.key == "hybrid":
        return f"{version.name} ({rn.layout(row['cores'], row['threads'])})"
    return version.name


def label_segments(ax, renderer, segments):
    """Writes each (left, width, y) segment's value inside it, where it fits with room."""
    pad = SEGMENT_PAD * ax.figure.dpi / 72
    for left, width, y in segments:
        label = ax.text(left + width / 2, y, rn.comma(width), ha="center", va="center",
                        fontsize=7.5, fontweight="bold", color="white")
        start, end = ax.transData.transform([(left, y), (left + width, y)])[:, 0]
        if label.get_window_extent(renderer).width + 2 * pad > end - start:
            label.remove()


def plot_phases(rows):
    headers, bars, y = [], [], 0.0
    for nodes, cores in PHASE_GROUPS:
        headers.append((y, f"{cores} núcleos, {nodes_name(nodes)}"))
        y += 0.9
        for version in VERSIONS:
            row = rows[(version.key, PHASES_N, nodes, cores)]
            bars.append((y, bar_name(version, row), row["mean_s"], phase_split(row)))
            y += 1
        y += 0.2
    fig, ax = plt.subplots(figsize=(WIDTH, 3.0), dpi=DPI, layout="constrained")
    style(ax, grid="x")
    segments, ends = [], []
    for y, _, total, parts in bars:
        left = 0.0
        for width, (_, color) in zip(parts, PHASES):
            if width > 0:
                ax.barh(y, width, left=left, height=0.62, color=color, edgecolor="white",
                        linewidth=0.8)
                segments.append((left, width, y))
            left += width
        ends.append(left)
        ax.annotate(f"{rn.comma(total)} s", (left, y), xytext=(3, 0), textcoords="offset points",
                    ha="left", va="center", fontsize=7.5, color=INK)
    for y, text in headers:
        ax.text(0, y, text, ha="left", va="center", fontsize=8, fontweight="bold", color=INK)
    ax.set_yticks([y for y, *_ in bars], labels=[name for _, name, *_ in bars])
    ax.tick_params(axis="y", labelcolor=INK, labelsize=8)
    ax.set_ylim(bars[-1][0] + 0.6, headers[0][0] - 0.6)
    ax.set_xlim(0, 1.12 * max(ends))
    ax.xaxis.set_major_formatter(comma_ticks(0))
    ax.set_xlabel("Tempo (s)", fontsize=8.5, color=MUTED)
    fig.legend(handles=[Patch(color=color, label=name) for name, color in PHASES],
               loc="outside upper center", ncol=len(PHASES), frameon=False, fontsize=8,
               labelcolor=INK, handlelength=1, handleheight=1)
    label_segments(ax, freeze_layout(fig), segments)
    return fig


FIGURES = [("fig07_speedup.png", plot_speedup), ("fig08_ganho.png", plot_gain),
           ("fig09_fases.png", plot_phases), ("fig10_eficiencia.png", plot_efficiency)]


def main(args):
    if len(args) != 1:
        sys.exit(f"usage: {sys.argv[0]} <output folder>")
    os.makedirs(args[0], exist_ok=True)
    rows = shown_rows(rn.load_configs(ROOT))
    for name, plot in FIGURES:
        path = os.path.join(args[0], name)
        fig = plot(rows)
        fig.savefig(path, dpi=DPI, facecolor="white")
        plt.close(fig)
        print(path)


if __name__ == "__main__":
    main(sys.argv[1:])
