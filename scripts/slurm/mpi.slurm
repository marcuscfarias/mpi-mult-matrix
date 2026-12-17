#!/bin/bash
#SBATCH --job-name=matmul-mpi
#SBATCH --partition=hype
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=20
#SBATCH --exclusive
#SBATCH --time=02:00:00
#SBATCH --output=results/raw/mpi/slurm-%j.out
#
# Measures the MPI versions, under the conditions of seq.slurm. One job per number
# of nodes, so that no node waits idle. From the project root on PCAD:
#   sbatch --nodes=2 --export=ALL,VERSIONS=ia,SIZES="1000 5000",CORES_LIST="20 40",REPS=5 \
#          --time=HH:MM:SS scripts/slurm/mpi.slurm
#
#   VERSIONS    programs to compare (bin/matmul_<version>), measured alternately
#   CORES_LIST  total numbers of processes; each one is split evenly among the nodes
#   OPT, PROFILE, REPS=0   as in seq.slurm
#   OPTIMIZED_FLAGS        what the version "opt" is compiled with, instead of OPT
#
# The sequential results of each size must be in results/raw/seq: they give the
# checksum that every run must repeat.

# Before "set -u": the Intel script reads unset variables.
source /home/intel/oneapi/vtune/2021.1.1/vtune-vars.sh > /dev/null

set -euo pipefail

: "${VERSIONS:?give the versions, e.g. VERSIONS=ia}"
: "${SIZES:?give the matrix sizes, e.g. SIZES=\"1000 5000\"}"
: "${CORES_LIST:?give the numbers of processes, e.g. CORES_LIST=\"1 2 4 10 20\"}"
: "${REPS:?give the number of repetitions, e.g. REPS=5}"
OPT=${OPT:--O2}
OPTIMIZED_FLAGS=${OPTIMIZED_FLAGS:--O3 -march=haswell}
PROFILE=${PROFILE:-yes}
case $PROFILE in yes|no) ;; *) echo "error: PROFILE must be yes or no" >&2; exit 1 ;; esac

readonly NETWORK=192.168.30.0/24   # private network of the PCAD nodes

project=$SLURM_SUBMIT_DIR
work=${SCRATCH:-/scratch/$USER}/mpi-mult-matrix/$SLURM_JOB_ID

export NODES=$SLURM_JOB_NUM_NODES
export OUT_DIR=$project/results/raw/mpi/$SLURM_JOB_ID
export VTUNE_DIR=$work/vtune

log() { echo "[$(date '+%F %T')] $*"; }
die() { echo "error: $*" >&2; exit 1; }
on_each_node() { srun --ntasks="$NODES" --ntasks-per-node=1 "$@"; }

set_performance_governor() {
    local cpu
    for cpu in $(seq 0 $(($(nproc --all) - 1))); do
        cpufreq-set -c "$cpu" -g performance || return 1
    done
}

record_job() {
    echo "job=$SLURM_JOB_ID nodes=$SLURM_JOB_NODELIST date=$(date -Is)"
    echo "commit=$(cat "$project/COMMIT" 2>/dev/null || echo unknown)"
    echo "versions=$VERSIONS sizes=$SIZES cores=$CORES_LIST reps=$REPS profile=$PROFILE opt=$OPT"
    echo "optimized_flags=$OPTIMIZED_FLAGS"
    echo "launcher=$(launcher '<cores>' '<cores per node>')"
    gcc --version | head -1
    mpirun --version | head -1
    echo "mpicc=$(mpicc --showme)"
    vtune --version | head -1
}

record_node() {
    echo "--- node=$(hostname)"
    echo "governor=$(sort -u /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | xargs)"
    uname -a
    lscpu | grep -E "^(Model name|CPU\(s\)|Thread|Core|Socket|L[123]|NUMA)"
    free -m
    ip -o -4 address show scope global
    local link
    for link in /sys/class/net/*; do
        echo "link ${link##*/}: $(cat "$link/operstate") $(cat "$link/speed" 2>/dev/null || true) Mb/s"
    done
}

# One process per physical core, filling one processor before the next. So 20
# processes use two processors in 1 node and also in 2 nodes, and the difference
# between them comes mainly from the network.
#
# The nodes also have a public network and Docker bridges. Left to choose, mpirun
# first tries an address that the other nodes cannot reach, and takes 2 minutes to
# give up; both its control connections and the messages use the private network.
launcher() {
    echo "mpirun -np $1 --map-by ppr:$2:node --bind-to core" \
         "--mca oob_tcp_if_include $NETWORK --mca btl_tcp_if_include $NETWORK"
}

# Function that does the computation of each version, for its CPU time in VTune,
# which names the function of the source even when the compiler inlined it.
kernel_of() {
    case $1 in
        ia)  echo update_row ;;
        opt) echo update_row_avx2 ;;
        *)   die "no kernel defined for version '$1'" ;;
    esac
}

# Recorded with each result.
flags_of() {
    case $1 in
        opt) echo "$OPTIMIZED_FLAGS" ;;
        *)   echo "$OPT" ;;
    esac
}

# The sequential version is the reference of correctness.
sequential_checksum() {
    awk -F, -v n="$1" '$1 == "seq" && $2 == n { print $NF; exit }' \
        "$project"/results/raw/seq/*/runs.csv
}

declare -A checksums
for n in $SIZES; do
    checksums[$n]=$(sequential_checksum "$n")
    [ -n "${checksums[$n]}" ] || die "no sequential result for n=$n"
done
for cores in $CORES_LIST; do
    [ $((cores % NODES)) -eq 0 ] || die "$cores processes do not split evenly among $NODES nodes"
done
for version in $VERSIONS; do kernel_of "$version" > /dev/null; done

mkdir -p "$OUT_DIR"
on_each_node mkdir -p "$work/bin" "$work/data" "$VTUNE_DIR"
cp -r "$project/Makefile" "$project/src" "$work"
cd "$work"
make OPT="$OPT" OPTIMIZED_FLAGS="$OPTIMIZED_FLAGS" bin/matgen $(printf 'bin/matmul_%s ' $VERSIONS)
# The other nodes need the programs on their own disk; the inputs, only process 0.
for version in $VERSIONS; do
    sbcast --force "bin/matmul_$version" "$work/bin/matmul_$version"
done

export -f set_performance_governor record_node
on_each_node bash -c set_performance_governor || log "warning: governor not changed"
record_job > "$OUT_DIR/env.txt"
on_each_node bash -c record_node >> "$OUT_DIR/env.txt"
for cores in $CORES_LIST; do
    echo "--- bindings with $cores processes"
    $(launcher "$cores" $((cores / NODES))) --report-bindings true 2>&1
done > "$OUT_DIR/bindings.txt"

for n in $SIZES; do
    bin/matgen "$n" "$n" "A$n.bin"
    bin/matgen "$n" "$n" "B$n.bin"
done

collect() {
    local analysis=$1 version=$2 n=$3 cores=$4 rep=$5
    log "$analysis $version n=$n cores=$cores rep=$rep"
    VERSION=$version CORES=$cores KERNEL=$(kernel_of "$version") \
        OPT=$(flags_of "$version") EXPECTED_CHECKSUM=${checksums[$n]} "$project/scripts/collect.sh" \
        "$analysis" "$n" "$rep" $(launcher "$cores" $((cores / NODES))) \
        "bin/matmul_$version" "A$n.bin" "B$n.bin"
}

# Same order as seq.slurm: official times first, repetitions outside. The versions
# are innermost, so that each pair to be compared runs close in time.
for rep in $(seq 1 "$REPS"); do
    for n in $SIZES; do
        for cores in $CORES_LIST; do
            for version in $VERSIONS; do
                collect timing "$version" "$n" "$cores" "$rep"
            done
        done
    done
done
if [ "$PROFILE" = yes ]; then
    for n in $SIZES; do
        for cores in $CORES_LIST; do
            for version in $VERSIONS; do
                collect hotspots "$version" "$n" "$cores" 1
                collect hpc-performance "$version" "$n" "$cores" 1
            done
        done
    done
    log "packing raw VTune results"
    cp $(printf 'bin/matmul_%s ' $VERSIONS) "$VTUNE_DIR"
    tar czf "$OUT_DIR/vtune.tar.gz" vtune
fi

on_each_node rm -rf "$work/data"
log "done: $OUT_DIR"
