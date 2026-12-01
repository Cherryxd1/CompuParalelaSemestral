#!/bin/bash
set -u
PERF=/tmp/perfdl/tools/usr/lib/linux-tools-6.8.0-151/perf
export LD_LIBRARY_PATH=/tmp/perfdl/libs/usr/lib/x86_64-linux-gnu
cd /mnt/c/Users/Equipo44Tesista/Documents/psparalel/bwt-dc || exit 1
mkdir -p profiling/results

echo "=== perf version ==="
"$PERF" version 2>&1 | tee profiling/results/perf_version.txt

echo "=== permission probe: perf stat -e cpu-clock (not a record) ==="
"$PERF" stat -e cpu-clock -- sleep 0.1 2>&1 | tail -8
echo "PROBE_RC=${PIPESTATUS[0]}"
