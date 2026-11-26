#!/usr/bin/env bash
# Instrumented phase campaign (-DPROFILE build, ./bwt_prof prof).
# Protocol: 1 warmup discarded + 5 timed runs per config; ascending order on odd
# reps, descending on even reps; OMP_PROC_BIND=close OMP_PLACES=cores.
# Configs: dc, par P=1, par P=12 on dna_10M and dna_50M.
# Outputs:
#   profiling/results/profile_raw.csv    one row per run (PROF line fields)
#   profiling/results/profile_levels.csv one row per (run, tree level)
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p profiling/results
OUT=profiling/results/profile_raw.csv
LEV=profiling/results/profile_levels.csv

LEAF=${LEAF:-32768}
GRAIN=${GRAIN:-16384}
DATASETS=${DATASETS:-"data/dna_10M data/dna_50M"}
REPS=${REPS:-5}

export OMP_PROC_BIND=close
export OMP_PLACES=cores

configs=("dc 0" "par 1" "par 12")

echo "dataset,algo,P,rep,total,setup,build,finish,leaf,merge,gap_setup,gap_binsearch,gap_extend,gap_write,n_leaves,n_merges,merges_gt_cutoff,merges_le_cutoff,cmp_calls,cmp_chars,cmp_max_chars,bterm_evals,bterm_true,par_prefix" > "$OUT"
echo "dataset,algo,P,rep,level,merges,avg_span,chars,time,pct" > "$LEV"

prof_run() {  # $1=dataset $2=algo $3=P
    local ds=$1 algo=$2 P=$3
    if [ "$algo" = "dc" ]; then
        ./bwt_prof prof dc "$ds" 0 "$LEAF" "$GRAIN"
    else
        OMP_NUM_THREADS="$P" ./bwt_prof prof par "$ds" 0 "$LEAF" "$GRAIN"
    fi
}

record_run() {  # $1=dataset $2=algo $3=P $4=rep
    local ds=$1 algo=$2 P=$3 rep=$4
    local out prof line
    out=$(prof_run "$ds" "$algo" "$P")
    prof=$(echo "$out" | grep '^PROF,')
    line=$(echo "$prof" | cut -d, -f9-)
    echo "$ds,$algo,$P,$rep,$line" >> "$OUT"
    echo "$out" | grep '^LEVEL,' | while IFS=, read -r _tag _la _th lv merges avg chars time pct; do
        echo "$ds,$algo,$P,$rep,$lv,$merges,$avg,$chars,$time,$pct" >> "$LEV"
    done || true
}

# Warmup (discarded).
for ds in $DATASETS; do
    for c in "${configs[@]}"; do
        set -- $c
        prof_run "$ds" "$1" "$2" > /dev/null
    done
done

for rep in $(seq 1 "$REPS"); do
    if [ $((rep % 2)) -eq 1 ]; then
        order=("${configs[@]}")
    else
        order=()
        for ((i = ${#configs[@]} - 1; i >= 0; i--)); do order+=("${configs[$i]}"); done
    fi
    for ds in $DATASETS; do
        for c in "${order[@]}"; do
            set -- $c
            record_run "$ds" "$1" "$2" "$rep"
        done
    done
done

echo "wrote $OUT and $LEV"
