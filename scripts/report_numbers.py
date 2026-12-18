#!/usr/bin/env python3
"""Works out every number that sections 6 and 7 of the report quote.

    python3 scripts/report_numbers.py

It prints them in numbered sections, after checking the data: a failed check stops it.

The report covers 1 and 2 nodes and n = 1000, 5000 and 10000. The runs on 3 nodes
and with n = 20000 are in results/raw as well, but stay out of it.

The times come from the runs.csv files through summarize.py, at full precision:
summary.csv rounds them to 4 decimals, which leaves a single significant digit in
the deviations of n = 1000.
"""
import csv
import glob
import math
import os
import re
import sys
from collections import namedtuple
from itertools import product

import summarize

Config = namedtuple("Config", "version n nodes cores threads")

REPORT_NODES = (1, 2)
REPORT_SIZES = (1000, 5000, 10000)
SD_DIGITS = 2  # significant digits of a standard deviation in the report
VERSION_LETTERS = {"seq": "S", "ia": "A", "opt": "V", "hybrid": "H"}


def in_scope(nodes, n):
    return nodes in REPORT_NODES and n in REPORT_SIZES


def comma(value, decimals=1):
    """The report is in Portuguese: decimal comma."""
    return f"{value:.{decimals}f}".replace(".", ",")


def format_mean_sd(mean, sd):
    """'mean ± sd', with SD_DIGITS significant digits in sd and the mean cut at the same place."""
    if sd <= 0:
        raise ValueError(f"the standard deviation must be positive, got {sd}")
    decimals = SD_DIGITS - 1 - math.floor(math.log10(sd))
    if round(sd, decimals) >= 10 ** (SD_DIGITS - decimals):  # 0.00996 -> 0.010
        decimals -= 1
    shown = max(decimals, 0)
    return f"{comma(round(mean, decimals), shown)} ± {comma(round(sd, decimals), shown)}"


def code(version, nodes):
    """Code of the configuration group in Table 2: the version's letter and the number of nodes."""
    letter = VERSION_LETTERS[version]
    return letter if version == "seq" else f"{letter}{nodes}"


def layout(cores, threads):
    return f"{cores // threads}×{threads}"


def one_process_per_node(config):
    """The hybrid layout the figures show: the fastest one in every configuration measured."""
    return config.cores // config.threads == config.nodes


def gain(t_ia, t_other):
    """G of Table 5, with the same n, nodes and cores."""
    return t_ia / t_other


def relative_efficiency(t1, tp, cores):
    """Er of Table 5: t1 is the same version on 1 core, so the gain of the loop cancels out."""
    return t1 / (cores * tp)


def communication_share(total, compute):
    """Share of the official time outside the computation of the slowest process."""
    return (total - compute) / total


def imbalance(compute_max, compute_min):
    """How much less the fastest process computed, relative to the slowest one."""
    return (compute_max - compute_min) / compute_max


ELEMENT_BYTES = 4  # int32, see src/common/matrix.h


def matrix_bytes(n):
    return ELEMENT_BYTES * n * n


def single_crossing_rate(n, distribute_s):
    """Network rate, in bytes/s, when B crosses the network once, as with one process per node.

    The processes are split evenly between the two nodes, so the rows of A of half of them,
    half of A, cross it too.
    """
    return (matrix_bytes(n) + matrix_bytes(n) / 2) / distribute_s


def b_crossings(n, distribute_s, rate):
    """How many copies of B the distribution time is worth at this rate, besides half of A."""
    return (distribute_s * rate - matrix_bytes(n) / 2) / matrix_bytes(n)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def kernel_counts(functions_csv, module):
    """Instructions a module retired and their CPI, from a VTune hotspots export.

    VTune reports inlined code by its source name (the AVX2 intrinsics, for instance),
    so the kernel is the whole module of the program, not one function.
    """
    rows = [row for row in read_csv(functions_csv)
            if row["Module"] == module and float(row["Instructions Retired"]) > 0]
    instructions = sum(float(row["Instructions Retired"]) for row in rows)
    if instructions == 0:
        raise ValueError(f"{functions_csv}: module {module} retired no instructions")
    cycles = sum(float(row["Instructions Retired"]) * float(row["Microarchitecture Usage:CPI Rate"])
                 for row in rows)
    return instructions, cycles / instructions


def cpu_outside_kernel(functions_csv, module):
    """CPU time spent outside a module, and in total, from a VTune hotspots export."""
    rows = read_csv(functions_csv)
    total = sum(float(row["CPU Time"]) for row in rows)
    inside = sum(float(row["CPU Time"]) for row in rows if row["Module"] == module)
    return total - inside, total


NUMA_REMOTE = re.compile(r"NUMA: % of Remote Accesses:\s*([\d.]+)%")


def numa_remote_pct(summary_text):
    """Share of the memory accesses that went to the other processor, from a VTune summary."""
    match = NUMA_REMOTE.search(summary_text)
    if match is None:
        raise ValueError("the VTune summary has no 'NUMA: % of Remote Accesses'")
    return float(match.group(1))


def runs_files(root):
    return sorted(glob.glob(os.path.join(root, "results", "raw", "*", "*", "runs.csv")))


def check_checksums(root):
    """Checks every run in scope, official or under VTune, against the sequential checksum.

    Returns how many runs were checked.
    """
    rows = [row for path in runs_files(root) for row in read_csv(path)
            if in_scope(int(row["nodes"]), int(row["n"]))]
    expected = {}
    for row in rows:
        if row["version"] == "seq":
            expected.setdefault(row["n"], set()).add(row["checksum"])
    for row in rows:
        if {row["checksum"]} != expected.get(row["n"]):
            raise ValueError(f"{row['version']} n={row['n']} cores={row['cores']} "
                             f"nodes={row['nodes']}: checksum {row['checksum']}, while the "
                             f"sequential version gives {sorted(expected.get(row['n'], []))}")
    return len(rows)


def load_configs(root):
    """The configurations in scope, with their times as summarize.py works them out."""
    configs = {}
    for row in summarize.summarize(summarize.read_runs(runs_files(root))):
        if in_scope(row["nodes"], row["n"]):
            configs[Config(row["version"], row["n"], row["nodes"], row["cores"],
                           row["threads"])] = row
    return configs


EXPECTED_CONFIGS = 84  # Table 2: 28 layouts, each with the 3 sizes
EXPECTED_RUNS = EXPECTED_CONFIGS * summarize.MIN_RUNS


def describe(config):
    return (f"{config.version} n={config.n}, nodes={config.nodes}, cores={config.cores}, "
            f"{layout(config.cores, config.threads)}")


def check_configs(configs):
    """Fails unless every configuration is there, with MIN_RUNS runs and a deviation under
    MAX_CV_PCT of the mean. Returns the one with the largest deviation, relative to its mean.
    """
    if len(configs) != EXPECTED_CONFIGS:
        raise ValueError(f"{len(configs)} configurations in scope, not {EXPECTED_CONFIGS}")
    for config, row in configs.items():
        if row["runs"] < summarize.MIN_RUNS:
            raise ValueError(f"{describe(config)}: only {row['runs']} runs")
        if row["cv_pct"] >= summarize.MAX_CV_PCT:
            raise ValueError(f"{describe(config)}: deviation of {row['cv_pct']:.1f}% of the mean")
    runs = sum(row["runs"] for row in configs.values())
    if runs != EXPECTED_RUNS:
        raise ValueError(f"{runs} official runs in scope, not {EXPECTED_RUNS}")
    return max(configs, key=lambda config: configs[config]["cv_pct"])


def figure_config(version, n, nodes, cores):
    """The configuration the figures show: for the hybrid version, one process per node."""
    return Config(version, n, nodes, cores, cores // nodes if version == "hybrid" else 1)


def table_order(layout_key):
    """Order of Table 2: version, nodes, cores and, for the same cores, fewer processes first."""
    version, nodes, cores, threads = layout_key
    return list(VERSION_LETTERS).index(version), nodes, cores, cores // threads


def table_layouts(configs):
    """(version, nodes, cores, threads) of every layout, in the order of Table 2."""
    return sorted({(c.version, c.nodes, c.cores, c.threads) for c in configs}, key=table_order)


def shown_time(row):
    return format_mean_sd(row["mean_s"], row["stdev_s"])


def table6_rows(configs):
    """Table 6: code, nodes, cores, processes × threads and the time of each n."""
    return [[code(version, nodes), str(nodes), str(cores), layout(cores, threads),
             *(shown_time(configs[Config(version, n, nodes, cores, threads)])
               for n in REPORT_SIZES)]
            for version, nodes, cores, threads in table_layouts(configs)]


def vtune_name(config, analysis):
    """Name of the files of a run under VTune, as collect.sh writes them.

    Each analysis ran once per configuration, hence r1.
    """
    threads = f"_t{config.threads}" if config.threads > 1 else ""
    return (f"{config.version}_n{config.n}_c{config.cores}_N{config.nodes}{threads}"
            f"_{analysis}_r1")


def vtune_export(root, file_name):
    """Path of a file exported from VTune; a copy in another job would make it ambiguous."""
    paths = glob.glob(os.path.join(glob.escape(root), "results", "raw", "*", "*", file_name))
    if len(paths) != 1:
        raise ValueError(f"{file_name}: expected in exactly one job, "
                         f"found in {len(paths)}: {paths}")
    return paths[0]


def run_config(row):
    """Configuration of a runs.csv row; files without the threads column had 1 per process."""
    return Config(row["version"], int(row["n"]), int(row["nodes"]), int(row["cores"]),
                  int(row.get("threads") or 1))


def vtune_row(root, config, analysis):
    """The runs.csv row of a configuration under a VTune analysis."""
    rows = [row for path in runs_files(root) for row in read_csv(path)
            if row["analysis"] == analysis and run_config(row) == config]
    if len(rows) != 1:
        raise ValueError(f"{describe(config)}: {len(rows)} runs under {analysis}, expected 1")
    return rows[0]


def kernel_module(version):
    return f"matmul_{version}"


PROFILED_N = 10000  # the size whose VTune profiles the report compares
TABLE7_VERSIONS = (("Sequencial", "seq"), ("IA", "ia"), ("AVX2", "opt"))


def table7_row(root, label, version):
    config = Config(version, PROFILED_N, 1, 1, 1)
    exported = vtune_export(root, vtune_name(config, "hotspots") + ".functions.csv")
    instructions, cpi = kernel_counts(exported, kernel_module(version))
    # C = A × B takes n³ multiplications of two elements, whatever the loop order.
    per_multiplication = instructions / PROFILED_N ** 3
    memory_bound = float(vtune_row(root, config, "hpc-performance")["memory_bound_pct"])
    return [label, comma(per_multiplication, 2), comma(cpi, 2),
            comma(per_multiplication * cpi, 2), comma(memory_bound, 1)]


def table7_rows(root):
    """Table 7: instructions per multiplication, CPI, cycles per multiplication and Memory
    Bound (%) of each version on 1 core, with n = PROFILED_N."""
    return [table7_row(root, label, version) for label, version in TABLE7_VERSIONS]


def b_copies_bytes(processes, n):
    """What the broadcast of B moves: a whole copy for every process but the root."""
    return (processes - 1) * matrix_bytes(n)


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MPI_VERSIONS = ("ia", "opt", "hybrid")
NODE_CORES = 20  # physical cores of a PCAD hype node
NETWORK_CORES = (NODE_CORES, 2 * NODE_CORES)  # the runs on 2 nodes
PHASE_GRID = ((1, NODE_CORES), *((2, cores) for cores in NETWORK_CORES))  # Figure 9
MB, GB = 1e6, 1e9

Gains = namedtuple("Gains", "n nodes cores avx2 hybrid opt_over_hybrid")


def section(title):
    print(f"\n== {title}")


def print_table(rows):
    """Rows of strings in aligned columns, the first one being the header."""
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]
    for row in rows:
        print("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())


def seconds(value):
    return comma(value, 4)


def percent(share):
    return comma(100 * share, 2)


def grid(configs):
    """(nodes, cores) of every MPI version, the axis of Figure 8."""
    return sorted({(c.nodes, c.cores) for c in configs if c.version == "ia"})


def fastest(configs, version, n):
    return min((c for c in configs if c.version == version and c.n == n),
               key=lambda c: configs[c]["mean_s"])


def rest(row):
    """What the phases leave of the total: the gathering of C and the waiting (see gather_s)."""
    return row["mean_s"] - row["distribute_s"] - row["compute_s"]


def print_checks(root, configs):
    section("1. Checks: the script stops when one fails")
    checked = check_checksums(root)
    noisiest = check_configs(configs)
    runs = sum(row["runs"] for row in configs.values())
    print(f"checksums equal to the sequential version's: {checked} runs, official and under VTune")
    print(f"configurations: {len(configs)}; official runs: {runs}, {summarize.MIN_RUNS} each")
    print(f"largest deviation: {comma(configs[noisiest]['cv_pct'], 2)}% of the mean, "
          f"{describe(noisiest)}")
    for n in REPORT_SIZES:
        avx2, hybrid = (configs[Config(v, n, 1, 1, 1)]["mean_s"] for v in ("opt", "hybrid"))
        print(f"same code in two jobs, AVX2 and hybrid on 1 core, n={n}: "
              f"{percent(abs(hybrid - avx2) / avx2)}% apart")


def print_table6(configs):
    section("2. Table 6: time in seconds, mean ± standard deviation of the runs")
    print_table([["code", "nodes", "cores", "P×T", *(f"n={n}" for n in REPORT_SIZES)],
                 *table6_rows(configs)])


def print_fastest(configs):
    section("3. Lowest time of each version (s)")
    rows = [["n", "version", "time", "configuration"]]
    for n, version in product(REPORT_SIZES, VERSION_LETTERS):
        best = fastest(configs, version, n)
        rows.append([str(n), version, shown_time(configs[best]), describe(best)])
    print_table(rows)


def print_speedups(configs):
    section("4. Speedup over the sequential version, S = T_seq / T (hybrid: 1 process per node)")
    columns = ((1, 1), (1, NODE_CORES), *((2, cores) for cores in NETWORK_CORES))
    rows = [["version", "n", *(f"nodes={nodes} cores={cores}" for nodes, cores in columns)]]
    for version, n in product(MPI_VERSIONS, REPORT_SIZES):
        speedups = (configs[figure_config(version, n, *column)]["speedup"] for column in columns)
        rows.append([version, str(n), *(comma(speedup, 2) for speedup in speedups)])
    print_table(rows)
    print_largest(configs, "speedup", "S")
    print_largest(configs, "efficiency", "E = S / p")


def print_largest(configs, column, name):
    for label, sizes in [*((f"n={n}", (n,)) for n in REPORT_SIZES), ("any n", REPORT_SIZES)]:
        best = max((c for c in configs if c.n in sizes), key=lambda c: configs[c][column])
        print(f"largest {name}, {label}: {comma(configs[best][column], 2)}, {describe(best)}")


def gain_rows(configs):
    for n, (nodes, cores) in product(REPORT_SIZES, grid(configs)):
        t = {v: configs[figure_config(v, n, nodes, cores)]["mean_s"] for v in MPI_VERSIONS}
        yield Gains(n, nodes, cores, gain(t["ia"], t["opt"]), gain(t["ia"], t["hybrid"]),
                    t["opt"] / t["hybrid"])


def print_gains(configs):
    section("5.1 Gain over the AI version, G = T_ia / T (hybrid: 1 process per node)")
    gains = list(gain_rows(configs))
    print_table([["n", "nodes", "cores", "G AVX2", "G hybrid", "T_opt / T_hybrid"],
                 *([str(g.n), str(g.nodes), str(g.cores),
                    *(comma(ratio, 2) for ratio in (g.avx2, g.hybrid, g.opt_over_hybrid))]
                   for g in gains)])
    for name, nodes in product(("avx2", "hybrid"), REPORT_NODES):
        values = [getattr(g, name) for g in gains if g.nodes == nodes]
        print(f"G {name}, {nodes} node(s): {comma(min(values), 2)}–{comma(max(values), 2)}")


def print_fastest_gain(configs):
    section("5.2 Lowest IA time over lowest hybrid time")
    for n in REPORT_SIZES:
        ia, hybrid = (configs[fastest(configs, v, n)] for v in ("ia", "hybrid"))
        print(f"n={n}: {shown_time(ia)} s / {shown_time(hybrid)} s = "
              f"{comma(gain(ia['mean_s'], hybrid['mean_s']), 2)}")


def hybrid_pairs(configs):
    """Hybrid layouts with the same n, nodes and cores: one process per node, then two."""
    return [(two._replace(threads=2 * two.threads), two) for two in sorted(configs)
            if two.version == "hybrid" and two.cores // two.threads == 2 * two.nodes]


def layout_cells(configs, config):
    row = configs[config]
    return [layout(config.cores, config.threads), shown_time(row), seconds(row["distribute_s"]),
            seconds(row["compute_s"])]


def print_hybrid_layouts(configs):
    section("5.3 Hybrid, one process per node against two (s)")
    phases = ["P×T", "time", "distribute", "compute"]
    rows = [["n", "nodes", "cores", *phases, *phases, "faster"]]
    for one, two in hybrid_pairs(configs):
        faster = min((one, two), key=lambda c: configs[c]["mean_s"])
        rows.append([str(one.n), str(one.nodes), str(one.cores), *layout_cells(configs, one),
                     *layout_cells(configs, two), layout(faster.cores, faster.threads)])
    print_table(rows)


def efficiency_of(configs, config):
    t1 = configs[config._replace(nodes=1, cores=1, threads=1)]["mean_s"]
    return relative_efficiency(t1, configs[config]["mean_s"], config.cores)


def print_relative_efficiency(configs):
    section("6. Relative efficiency, Er = T1 / (p × Tp), T1 of the same version on 1 core")
    rows = [["code", "nodes", "cores", "P×T", *(f"n={n}" for n in REPORT_SIZES)]]
    for version, nodes, cores, threads in table_layouts(configs):
        if version in MPI_VERSIONS:
            efficiencies = (efficiency_of(configs, Config(version, n, nodes, cores, threads))
                            for n in REPORT_SIZES)
            rows.append([code(version, nodes), str(nodes), str(cores), layout(cores, threads),
                         *(comma(efficiency, 2) for efficiency in efficiencies)])
    print_table(rows)


def phase_cells(config, row):
    return [config.version, str(config.n), str(config.nodes), str(config.cores),
            layout(config.cores, config.threads), seconds(row["mean_s"]),
            seconds(row["distribute_s"]), seconds(row["compute_s"]), seconds(rest(row)),
            percent(communication_share(row["mean_s"], row["compute_s"])),
            percent(imbalance(row["compute_s"], row["compute_min_s"]))]


def print_phases(configs):
    section("7. Phases of the MPI runs with more than one process (s)")
    print("rest = total - distribute - compute: gathering of C and waiting; "
          "communication = 1 - compute / total; imbalance = (compute - compute_min) / compute")
    rows = [["version", "n", "nodes", "cores", "P×T", "total", "distribute", "compute", "rest",
             "communication (%)", "imbalance (%)"]]
    for version, nodes, cores, threads in table_layouts(configs):
        if version in MPI_VERSIONS and cores // threads > 1:
            rows += [phase_cells(config, configs[config]) for config in
                     (Config(version, n, nodes, cores, threads) for n in REPORT_SIZES)]
    print_table(rows)


def calibrated_rates(configs):
    """Network rate for each n and cores, where B crosses the network once."""
    return {(n, cores): single_crossing_rate(
                n, configs[figure_config("hybrid", n, 2, cores)]["distribute_s"])
            for n, cores in product(REPORT_SIZES, NETWORK_CORES)}


def print_network(configs):
    section("8. Network model on 2 nodes, calibrated on the hybrid with 1 process per node "
            "(MB = 10^6 bytes)")
    rates = calibrated_rates(configs)
    print_table([["n", *(f"MB/s with {cores} cores" for cores in NETWORK_CORES)],
                 *([str(n), *(comma(rates[n, cores] / MB, 1) for cores in NETWORK_CORES)]
                   for n in REPORT_SIZES)])
    print_b_crossings(configs, rates)
    print_gather_check(configs, rates)


def print_b_crossings(configs, rates):
    print(f"\ncopies of B the distribution is worth, at the rate with {NODE_CORES} cores "
          "and the same n:")
    rows = [["version", "n", "cores", "distribute (s)", "B crossings"]]
    for version, n, cores in product(("ia", "opt"), REPORT_SIZES, NETWORK_CORES):
        distribute = configs[Config(version, n, 2, cores, 1)]["distribute_s"]
        rows.append([version, str(n), str(cores), seconds(distribute),
                     comma(b_crossings(n, distribute, rates[n, NODE_CORES]), 2)])
    print_table(rows)


def print_gather_check(configs, rates):
    print("\nrest (total - distribute - compute) against half of C crossing the network once:")
    rows = [["version", "n", "cores", "rest (s)", "half of C / rate (s)"]]
    for version, n, cores in product(MPI_VERSIONS, REPORT_SIZES, NETWORK_CORES):
        row = configs[figure_config(version, n, 2, cores)]
        rows.append([version, str(n), str(cores), seconds(rest(row)),
                     seconds(matrix_bytes(n) / 2 / rates[n, NODE_CORES])])
    print_table(rows)


def print_table7(root):
    section(f"9. Table 7: computation on 1 core, n={PROFILED_N}, from VTune")
    print_table([["version", "instructions/mult.", "CPI", "cycles/mult.", "Memory Bound (%)"],
                 *table7_rows(root)])
    for n in REPORT_SIZES:
        config = Config("seq", n, 1, 1, 1)
        cpi = float(vtune_row(root, config, "hotspots")["cpi"])
        memory_bound = float(vtune_row(root, config, "hpc-performance")["memory_bound_pct"])
        print(f"sequential, n={n}: CPI {comma(cpi, 2)} (whole program, hotspots), "
              f"Memory Bound {comma(memory_bound, 1)}%")


def remote_accesses(root, config):
    path = vtune_export(root, vtune_name(config, "hpc-performance") + ".summary.txt")
    with open(path, encoding="utf-8") as file:
        return numa_remote_pct(file.read())


def print_numa(root, configs):
    section(f"10. NUMA: hybrid, n={PROFILED_N}, 1 node, {NODE_CORES} cores")
    one, two = (Config("hybrid", PROFILED_N, 1, NODE_CORES, threads)
                for threads in (NODE_CORES, NODE_CORES // 2))
    print_table([["P×T", "remote accesses (%)", "compute (s)"],
                 *([layout(c.cores, c.threads), comma(remote_accesses(root, c), 1),
                    seconds(configs[c]["compute_s"])] for c in (one, two))])
    print(f"compute of {layout(one.cores, one.threads)} over that of "
          f"{layout(two.cores, two.threads)}, minus 1: "
          f"{percent(configs[one]['compute_s'] / configs[two]['compute_s'] - 1)}%")


def print_waiting(root):
    section(f"11. CPU time outside the kernel, n={PROFILED_N}, under hotspots "
            "(VTune sees only the node of process 0)")
    rows = [["version", "nodes", "cores", "outside (s)", "total (s)", "outside (%)"]]
    for (nodes, cores), version in product(PHASE_GRID, MPI_VERSIONS):
        config = figure_config(version, PROFILED_N, nodes, cores)
        exported = vtune_export(root, vtune_name(config, "hotspots") + ".functions.csv")
        outside, total = cpu_outside_kernel(exported, kernel_module(version))
        rows.append([version, str(nodes), str(cores), comma(outside, 1), comma(total, 1),
                     percent(outside / total)])
    print_table(rows)


def print_volume():
    section("12. Copies of B in the broadcast, (P - 1) × 4n² bytes (GB = 10^9 bytes)")
    print(f"{NODE_CORES} processes, n={PROFILED_N}: "
          f"{comma(b_copies_bytes(NODE_CORES, PROFILED_N) / GB, 1)} GB")


def print_tie(configs):
    n = min(REPORT_SIZES)
    section(f"13. AVX2 against IA on 2 nodes, n={n} (s)")
    rows = [["cores", "IA", "AVX2", "(T_ia - T_opt) / larger deviation"]]
    for cores in NETWORK_CORES:
        ia, opt = (configs[Config(version, n, 2, cores, 1)] for version in ("ia", "opt"))
        apart = (ia["mean_s"] - opt["mean_s"]) / max(ia["stdev_s"], opt["stdev_s"])
        rows.append([str(cores), shown_time(ia), shown_time(opt), comma(apart, 1)])
    print_table(rows)


def main():
    # Redirected to a file on Windows, the output would be in the ANSI code page, not UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")
    configs = load_configs(ROOT)
    print_checks(ROOT, configs)
    print_table6(configs)
    print_fastest(configs)
    print_speedups(configs)
    print_gains(configs)
    print_fastest_gain(configs)
    print_hybrid_layouts(configs)
    print_relative_efficiency(configs)
    print_phases(configs)
    print_network(configs)
    print_table7(ROOT)
    print_numa(ROOT, configs)
    print_waiting(ROOT)
    print_volume()
    print_tie(configs)


if __name__ == "__main__":
    main()
