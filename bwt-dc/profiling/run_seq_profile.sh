#!/usr/bin/env bash
# Corrected SEQUENTIAL profile campaign.
#
# Why two builds:
#   * CLEAN build (./bwt): Timings (setup/build/finish/leaf/merge) are compiled in
#     and carry NO per-char counter, so the phase split is unbiased.
#   * PROFILE build (./bwt_prof): only for merge sub-phases, counters and the
#     per-level distribution. Its t_leaf is inflated by the cmp_suf counter, so it
#     is NEVER used for the absolute phase table.
#
# Protocol: 1 warmup discarded + N timed runs per dataset; dataset order alternates
# each rep; the process is pinned with `taskset -c PIN_CPU` (see note below); peak
# RSS from /usr/bin/time -v. Sequential path (dc) only.
#
# Pinning note (WSL2): lscpu -e exposes no MAXMHZ and /sys/.../cpufreq is absent, so
# the real P/E topology and per-core frequency are not visible. We therefore cannot
# select a P-core by frequency; we pin to a fixed logical CPU to stop migration,
# which is the largest controllable source of run-to-run variance. Limitation is
# reported as such in the report.
#
# Outputs:
#   profiling/results/seq_clean.csv   (CLEAN build, unbiased phases + wall + RSS)
#   profiling/results/seq_prof.csv    (PROFILE build, merge sub-phases + counters)
#   profiling/results/seq_levels.csv  (PROFILE build, per tree level)
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p profiling/results

LEAF=${LEAF:-32768}
GRAIN=${GRAIN:-16384}
CLEAN_DS=${CLEAN_DS:-"10M 20M 30M 50M"}
PROF_DS=${PROF_DS:-"10M 50M"}
CLEAN_REPS=${CLEAN_REPS:-5}
PROF_REPS=${PROF_REPS:-3}

# Real arrays: a scalar string breaks ${ARR[$i]} under `set -u`.
read -ra CLEAN_ARR <<< "$CLEAN_DS"
read -ra PROF_ARR <<< "$PROF_DS"

# CPU pinning. WSL2 exposes neither lscpu MAXMHZ nor /sys cpufreq, so we cannot
# select a P-core by frequency; we pin to a fixed logical CPU so the sequential
# run never migrates, which removes the largest source of session-to-session
# variance. Override with PIN_CPU=<n>.
PIN_CPU=${PIN_CPU:-0}
TASKSET=""
if command -v taskset >/dev/null 2>&1; then TASKSET="taskset -c $PIN_CPU"; fi
echo "pinning: ${TASKSET:-none (taskset not found)}  PIN_CPU=$PIN_CPU"

CLEAN_OUT=profiling/results/seq_clean.csv
PROF_OUT=profiling/results/seq_prof.csv
LEV_OUT=profiling/results/seq_levels.csv

export OMP_PROC_BIND=close
export OMP_PLACES=cores

echo "dataset,rep,seconds,setup,build,finish,leaf,merge,root_merge,maxrss_kb" > "$CLEAN_OUT"
echo "dataset,rep,total,setup,build,finish,leaf,merge,gap_setup,gap_binsearch,gap_extend,gap_write,n_leaves,n_merges,merges_gt_cutoff,merges_le_cutoff,cmp_calls,cmp_chars,cmp_max_chars,bterm_evals,bterm_true" > "$PROF_OUT"
echo "dataset,rep,level,merges,avg_span,chars,time,pct" > "$LEV_OUT"

TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT

clean_run() {  # $1=ds $2=rep
    local ds=$1 rep=$2 sec phase rss
    /usr/bin/time -v $TASKSET ./bwt run dc "data/dna_$ds" 0 "$LEAF" "$GRAIN" \
        >"$TMPD/o" 2>"$TMPD/e"
    sec=$(awk -F, 'NR==1{print $6}' "$TMPD/o")
    phase=$(grep '^timing,dc,' "$TMPD/e" | head -1 | cut -d, -f3-8)
    rss=$(grep 'Maximum resident set size' "$TMPD/e" | grep -oE '[0-9]+' | head -1)
    if [ "$rep" != "0" ]; then
        echo "$ds,$rep,$sec,$phase,$rss" >> "$CLEAN_OUT"
    fi
    echo "  clean $ds rep=$rep sec=$sec rss=${rss}KB"
}

prof_run() {  # $1=ds $2=rep
    local ds=$1 rep=$2 prof body
    $TASKSET ./bwt_prof prof dc "data/dna_$ds" 0 "$LEAF" "$GRAIN" >"$TMPD/o" 2>/dev/null
    if [ "$rep" = "0" ]; then
        echo "  prof  $ds warmup done"
        return
    fi
    prof=$(grep '^PROF,' "$TMPD/o" | head -1)
    body=$(echo "$prof" | cut -d, -f9-27)
    echo "$ds,$rep,$body" >> "$PROF_OUT"
    grep '^LEVEL,' "$TMPD/o" | while IFS=, read -r _tag _algo _th lv merges avg chars time pct; do
        echo "$ds,$rep,$lv,$merges,$avg,$chars,$time,$pct" >> "$LEV_OUT"
    done
    echo "  prof  $ds rep=$rep done"
}

echo "== CLEAN warmup =="
for ds in "${CLEAN_ARR[@]}"; do clean_run "$ds" 0; done

echo "== CLEAN timed ($CLEAN_REPS reps) =="
for rep in $(seq 1 "$CLEAN_REPS"); do
    if [ $((rep % 2)) -eq 1 ]; then
        order=("${CLEAN_ARR[@]}")
    else
        order=()
        for ((i = ${#CLEAN_ARR[@]} - 1; i >= 0; i--)); do order+=("${CLEAN_ARR[$i]}"); done
    fi
    for ds in "${order[@]}"; do clean_run "$ds" "$rep"; done
done

echo "== PROFILE warmup =="
for ds in "${PROF_ARR[@]}"; do prof_run "$ds" 0; done

echo "== PROFILE timed ($PROF_REPS reps) =="
for rep in $(seq 1 "$PROF_REPS"); do
    for ds in "${PROF_ARR[@]}"; do prof_run "$ds" "$rep"; done
done

echo "== DONE =="
echo "wrote $CLEAN_OUT $PROF_OUT $LEV_OUT"
