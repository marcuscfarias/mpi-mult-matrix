#!/usr/bin/env python3
"""Summarizes runs.csv files: mean, standard deviation, speedup and efficiency.

    python3 scripts/summarize.py results/raw/seq/*/runs.csv > results/summary.csv

Only the runs without VTune (timing) count, and the official time is multiply_s.
Speedup is relative to the mean of the sequential version with the same n and the
same optimization flags, and is left empty when that reference is not among the
files. The optimized version has flags of its own: its reference is the sequential
version with REFERENCE_OPT, and so is that of the hybrid one. The MPI versions also
get the mean of each phase.

"cores" is the total, processes x threads. Files recorded before the hybrid version
have no "threads" column: all their programs had one thread per process.
"""
import csv
import statistics
import sys
from collections import defaultdict

REFERENCE = "seq"
REFERENCE_OPT = "-O2"
VERSIONS_WITH_OWN_FLAGS = {"opt", "hybrid"}
OFFICIAL = "timing"
OFFICIAL_TIME = "multiply_s"
PHASES = ["distribute_s", "compute_s", "compute_min_s", "gather_s"]
MIN_RUNS = 5
MAX_CV_PCT = 5.0

FIELDS = ["version", "opt", "n", "cores", "nodes", "threads", "runs", "mean_s", "stdev_s",
          "cv_pct", "read_s", "total_s", "speedup", "efficiency", *PHASES]


def read_runs(paths):
    """Groups the official runs by configuration."""
    groups = defaultdict(list)
    for path in paths:
        with open(path, newline="") as file:
            for row in csv.DictReader(file):
                if row["analysis"] == OFFICIAL:
                    key = (row["version"], row["opt"], int(row["n"]),
                           int(row["cores"]), int(row["nodes"]),
                           int(row.get("threads") or 1))
                    groups[key].append(row)
    return groups


def mean_of(runs, column):
    return statistics.mean(float(run[column]) for run in runs)


def phase_mean(runs, phase):
    """None for the sequential version, which has no phases."""
    if not all(run.get(phase) for run in runs):
        return None
    return mean_of(runs, phase)


def summarize(groups):
    reference = {(opt, n): mean_of(runs, OFFICIAL_TIME)
                 for (version, opt, n, *_), runs in groups.items()
                 if version == REFERENCE}
    for key in sorted(groups):
        version, opt, n, cores, nodes, threads = key
        runs = groups[key]
        mean = mean_of(runs, OFFICIAL_TIME)
        # Sample standard deviation: the runs are a sample of the possible ones.
        stdev = (statistics.stdev(float(run[OFFICIAL_TIME]) for run in runs)
                 if len(runs) > 1 else None)
        reference_opt = REFERENCE_OPT if version in VERSIONS_WITH_OWN_FLAGS else opt
        reference_mean = reference.get((reference_opt, n))
        speedup = None if reference_mean is None else reference_mean / mean
        yield {
            "version": version, "opt": opt, "n": n, "cores": cores, "nodes": nodes,
            "threads": threads,
            "runs": len(runs), "mean_s": mean, "stdev_s": stdev,
            "cv_pct": None if stdev is None else 100 * stdev / mean,
            "read_s": mean_of(runs, "read_s"),
            "total_s": mean_of(runs, "total_s"),
            "speedup": speedup,
            "efficiency": None if speedup is None else speedup / cores,
            **{phase: phase_mean(runs, phase) for phase in PHASES},
        }


def warn(row):
    label = (f"{row['version']} n={row['n']} cores={row['cores']} "
             f"nodes={row['nodes']} threads={row['threads']}")
    if row["runs"] < MIN_RUNS:
        print(f"warning: {label}: only {row['runs']} of {MIN_RUNS} runs", file=sys.stderr)
    if row["cv_pct"] is not None and row["cv_pct"] > MAX_CV_PCT:
        print(f"warning: {label}: deviation is {row['cv_pct']:.1f}% of the mean, "
              f"repeat the configuration", file=sys.stderr)


def main(paths):
    if not paths:
        sys.exit("usage: summarize.py <runs.csv>...")
    writer = csv.DictWriter(sys.stdout, FIELDS, lineterminator="\n")
    writer.writeheader()
    for row in summarize(read_runs(paths)):
        warn(row)
        writer.writerow({field: f"{value:.4f}" if isinstance(value, float) else value
                         for field, value in row.items()})


if __name__ == "__main__":
    main(sys.argv[1:])
