#!/usr/bin/env bash
# Benchmark: sequential D&C vs OpenMP parallel D&C (fixed leaf/grain).
# Usage: ./bench.sh [SRC [NMAX [LEAF [GRAIN [REPS]]]]]
#   SRC   file path or gen:N[:sigma] (default gen:1000000:4)
#   P_LIST env: thread counts (default "1 2 4 8")
# Output: CSV lines on stdout; run with warmup excluded from results.
# Guide: see BENCH.md.
set -u
SRC=${1:-gen:1000000:4}
NMAX=${2:-0}
LEAF=${3:-32768}
GRAIN=${4:-16384}
REPS=${5:-5}
P_LIST=${P_LIST:-"1 2 4 8 12"}

cd "$(dirname "$0")"
make bwt > /dev/null

echo "algo,threads,n,leaf,grain,seconds"
./bwt run dc "$SRC" "$NMAX" "$LEAF" "$GRAIN" > /dev/null      # warmup seq
for _ in $(seq 1 "$REPS"); do ./bwt run dc "$SRC" "$NMAX" "$LEAF" "$GRAIN"; done
for P in $P_LIST; do
  OMP_NUM_THREADS="$P" OMP_PROC_BIND=close ./bwt run par "$SRC" "$NMAX" "$LEAF" "$GRAIN" > /dev/null  # warmup
  for _ in $(seq 1 "$REPS"); do OMP_NUM_THREADS="$P" OMP_PROC_BIND=close ./bwt run par "$SRC" "$NMAX" "$LEAF" "$GRAIN"; done
done
