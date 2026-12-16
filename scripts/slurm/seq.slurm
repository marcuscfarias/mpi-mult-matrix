#!/bin/bash
#SBATCH --job-name=matmul-seq
#SBATCH --partition=hype
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=40
#SBATCH --exclusive
#SBATCH --time=02:00:00
#SBATCH --output=results/raw/seq/slurm-%j.out
#
# Measures the sequential version. From the project root on PCAD:
#   sbatch --export=ALL,SIZES="1000 5000",REPS=5 --time=HH:MM:SS scripts/slurm/seq.slurm
#
# Optional:
#   OPT      the optimization flags ("-O2" if not given)
#   PROFILE  "no" skips the VTune runs; REPS=0 keeps only them. Together they split
#            a long size into two jobs, which may run on different nodes.

# Before "set -u": the Intel script reads unset variables.
source /home/intel/oneapi/vtune/2021.1.1/vtune-vars.sh > /dev/null

set -euo pipefail

: "${SIZES:?give the matrix sizes, e.g. SIZES=\"1000 5000\"}"
: "${REPS:?give the number of repetitions, e.g. REPS=5}"
export OPT=${OPT:--O2}
PROFILE=${PROFILE:-yes}
case $PROFILE in yes|no) ;; *) echo "error: PROFILE must be yes or no" >&2; exit 1 ;; esac

# Core 0 tends to serve interrupts.
readonly PIN="taskset -c 2"

project=$SLURM_SUBMIT_DIR
# The inputs and the VTune results stay on the local disk: $HOME is on the network
# and its speed depends on the other users.
work=${SCRATCH:-/scratch/$USER}/mpi-mult-matrix/$SLURM_JOB_ID

export VERSION=seq CORES=1 NODES=1 KERNEL=matmul
export OUT_DIR=$project/results/raw/seq/$SLURM_JOB_ID
export VTUNE_DIR=$work/vtune

log() { echo "[$(date '+%F %T')] $*"; }

set_performance_governor() {
    local cpu
    for cpu in $(seq 0 $(($(nproc --all) - 1))); do
        cpufreq-set -c "$cpu" -g performance || return 1
    done
}

record_environment() {
    echo "job=$SLURM_JOB_ID node=$(hostname) date=$(date -Is)"
    echo "commit=$(cat "$project/COMMIT" 2>/dev/null || echo unknown)"
    echo "sizes=$SIZES reps=$REPS profile=$PROFILE opt=$OPT pin=$PIN"
    echo "governor=$(sort -u /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | xargs)"
    echo "driver=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver)"
    echo "no_turbo=$(cat /sys/devices/system/cpu/intel_pstate/no_turbo 2>/dev/null || echo n/a)"
    gcc --version | head -1
    vtune --version | head -1
    uname -a
    lscpu
    free -m
    df -h "$work"
}

mkdir -p "$OUT_DIR" "$VTUNE_DIR"
cp -r "$project/Makefile" "$project/src" "$work"
cd "$work"
mkdir -p bin data
make OPT="$OPT" bin/matmul_seq bin/matgen

set_performance_governor || log "warning: governor not changed"
record_environment > "$OUT_DIR/env.txt"

for n in $SIZES; do
    bin/matgen "$n" "$n" "A$n.bin"
    bin/matgen "$n" "$n" "B$n.bin"
done

# The first run of each size gives the checksum that the others must repeat.
declare -A checksums
collect() {
    local analysis=$1 n=$2 rep=$3 row
    log "$analysis n=$n rep=$rep"
    row=$(EXPECTED_CHECKSUM=${checksums[$n]:-} "$project/scripts/collect.sh" \
        "$analysis" "$n" "$rep" $PIN bin/matmul_seq "A$n.bin" "B$n.bin")
    echo "$row"
    checksums[$n]=${row##*,}
}

# Official times come first: if the job reaches its time limit, only the
# diagnosis is lost.
# Repetitions outside, so that a disturbance does not fall on a single size.
for rep in $(seq 1 "$REPS"); do
    for n in $SIZES; do
        collect timing "$n" "$rep"
    done
done
if [ "$PROFILE" = yes ]; then
    for n in $SIZES; do
        collect hotspots "$n" 1
        collect hpc-performance "$n" 1
    done

    # Raw results, to open in the VTune GUI: the local disk is not reachable from
    # the frontend and is purged. The GUI needs the binary to show the assembly.
    log "packing raw VTune results"
    cp bin/matmul_seq "$VTUNE_DIR"
    tar czf "$OUT_DIR/vtune.tar.gz" vtune
fi

rm -f data/*.bin
log "done: $OUT_DIR"
