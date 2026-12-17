#!/bin/bash
# Runs any command once and appends its metrics to runs.csv.
#
#   collect.sh <timing|hotspots|hpc-performance> <n> <rep> <command> [args...]
#
# "timing" runs the command alone and gives the official time; the others run it
# under VTune, to explain that time. The command must print checksum=, read_s=,
# multiply_s= and total_s=. The phases of the MPI versions (PHASES, below) are
# recorded when printed, and left empty otherwise.
#
# An MPI program is given with its launcher (mpirun ... program). VTune then sees
# only the node of process 0, and the CPU time adds up its processes.
#
# It knows nothing about the version being measured, which is described by:
#   VERSION  CORES  NODES  OPT   labels copied to runs.csv
#   THREADS                      threads per process, 1 if not given; CORES is the
#                                total, processes x threads. Must agree with the
#                                threads= printed by the program, if it prints one
#   KERNEL                       function whose CPU time is reported
#   OUT_DIR                      receives runs.csv and the exported reports
#   VTUNE_DIR                    receives the raw results (large; use a local disk)
#   EXPECTED_CHECKSUM            fails if the program prints another one; set it
#                                empty in the run that provides the reference
set -euo pipefail

readonly SAMPLING_MS=10   # the same for every size, so that overhead is comparable
readonly HEADER=version,n,cores,nodes,threads,rep,analysis,opt,read_s,multiply_s,total_s,elapsed_s,kernel_cpu_s,cpi,memory_bound_pct,cache_bound_pct,dram_avg_gbs,dram_package_avg_gbs,distribute_s,compute_s,compute_min_s,gather_s,checksum
readonly PHASES=(distribute_s compute_s compute_min_s gather_s)

die() { echo "error: $*" >&2; exit 1; }

[ $# -ge 4 ] || die "usage: collect.sh <timing|hotspots|hpc-performance> <n> <rep> <command> [args...]"
: "${VERSION:?}" "${CORES:?}" "${NODES:?}" "${OPT:?}" "${KERNEL:?}"
: "${OUT_DIR:?}" "${VTUNE_DIR:?}" "${EXPECTED_CHECKSUM?}"

THREADS=${THREADS:-1}

analysis=$1 n=$2 rep=$3
shift 3

case $analysis in
    timing)          knobs=() ;;
    hotspots)        knobs=(-knob sampling-mode=hw) ;;
    hpc-performance) knobs=(-knob collect-memory-bandwidth=true) ;;
    *)               die "unknown analysis '$analysis'" ;;
esac

layout=c${CORES}_N${NODES}
[ "$THREADS" -eq 1 ] || layout+=_t$THREADS
name=${VERSION}_n${n}_${layout}_${analysis}_r${rep}
result=$VTUNE_DIR/$name
report=$OUT_DIR/$name

# Value of a "Label: value" line of the summary, without units or separators.
summary_value() {
    awk -v label="$1:" '
        { line = $0; sub(/^ +/, "", line) }
        index(line, label) == 1 {
            value = substr(line, length(label) + 1)
            gsub(/,/, "", value)
            print value + 0
            exit
        }' "$report.summary.txt"
}

# CPU time of KERNEL itself; the column is found by name, not by position.
kernel_cpu_time() {
    awk -F, -v kernel="$KERNEL" '
        NR == 1 { for (i = 1; i <= NF; i++) if ($i == "CPU Time") column = i; next }
        $1 == kernel && column { print $column; exit }' "$report.functions.csv"
}

# Average column of one row of the bandwidth table; the last column is the share
# of time with high bandwidth. VTune may report a lower average for the whole node
# than for a single package, so both are kept.
dram_average() {
    awk -v domain="$1, GB/sec" '
        { line = $0; sub(/^ +/, "", line) }
        index(line, domain) == 1 { print $(NF - 1); exit }' "$report.summary.txt"
}

# Value of "key=value" in the output of the program; empty if there is none.
optional_program_value() {
    sed -n "s/.*\b$1=\([0-9a-f.]*\).*/\1/p" "$report.stdout.txt"
}

program_value() {
    local value
    value=$(optional_program_value "$1")
    [ -n "$value" ] || die "$name: no $1 in $report.stdout.txt"
    echo "$value"
}

run_alone() {
    "$@" > "$report.stdout.txt" 2> "$report.stderr.txt" ||
        die "run failed, see $report.stderr.txt"
}

# The default limit stops collecting at 1000 MB, which long runs could reach.
run_under_vtune() {
    vtune -collect "$analysis" "${knobs[@]}" -knob sampling-interval=$SAMPLING_MS \
          -data-limit=0 -finalization-mode=full -no-summary \
          -result-dir "$result" -- "$@" > "$report.stdout.txt" 2> "$report.vtune.log" ||
        die "collection failed, see $report.vtune.log"
}

export_report() {
    vtune -report "$@" -result-dir "$result" -quiet 2>> "$report.vtune.log" ||
        die "$name: exporting the $1 report failed, see $report.vtune.log"
}

export_vtune_reports() {
    export_report summary > "$report.summary.txt"
    export_report hotspots -format csv -csv-delimiter comma > "$report.functions.csv"
    export_report hotspots -group-by source-line -format csv -csv-delimiter comma \
        > "$report.lines.csv"
}

if [ "$analysis" = timing ]; then
    run_alone "$@"
else
    run_under_vtune "$@"
fi

checksum=$(program_value checksum)
[ "$checksum" = "${EXPECTED_CHECKSUM:-$checksum}" ] ||
    die "$name: checksum '$checksum' differs from the expected '$EXPECTED_CHECKSUM'"
# A lost OMP_NUM_THREADS would give right results, but with the wrong number of cores.
threads=$(optional_program_value threads)
[ "${threads:-1}" = "$THREADS" ] ||
    die "$name: the program used ${threads:-1} thread(s) per process, not $THREADS"
read_s=$(program_value read_s)
multiply_s=$(program_value multiply_s)
total_s=$(program_value total_s)
phases=''
for phase in "${PHASES[@]}"; do
    phases+=$(optional_program_value "$phase"),
done

elapsed='' kernel_cpu='' cpi='' memory_bound='' cache_bound='' dram='' dram_package=''
if [ "$analysis" != timing ]; then
    export_vtune_reports
    elapsed=$(summary_value "Elapsed Time")
    [ -n "$elapsed" ] || die "$name: no Elapsed Time in $report.summary.txt"
    cpi=$(summary_value "CPI Rate")
fi
case $analysis in
    hotspots)
        kernel_cpu=$(kernel_cpu_time)
        # Possible in runs of a few milliseconds, and no reason to lose the next ones.
        [ -n "$kernel_cpu" ] ||
            echo "warning: $name: no samples in function '$KERNEL'" >&2 ;;
    hpc-performance)
        memory_bound=$(summary_value "Memory Bound")
        cache_bound=$(summary_value "Cache Bound")
        dram=$(dram_average DRAM)
        dram_package=$(dram_average 'DRAM Single-Package') ;;
esac

[ -f "$OUT_DIR/runs.csv" ] || echo "$HEADER" > "$OUT_DIR/runs.csv"
echo "$VERSION,$n,$CORES,$NODES,$THREADS,$rep,$analysis,$OPT,$read_s,$multiply_s,$total_s,$elapsed,$kernel_cpu,$cpi,$memory_bound,$cache_bound,$dram,$dram_package,$phases$checksum" \
    | tee -a "$OUT_DIR/runs.csv"
