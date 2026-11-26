#!/usr/bin/env bash
# Clean timing campaign (normal build, no -DPROFILE).
# Protocol: 1 warmup discarded + 5 timed runs per config; configs are visited in
# ascending order on odd reps and descending on even reps; affinity fixed with
# OMP_PROC_BIND=close OMP_PLACES=cores; peak RSS from /usr/bin/time -v.
# Output: profiling/results/clean_timings_raw.csv
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p profiling/results
OUT=profiling/results/clean_timings_raw.csv

LEAF=${LEAF:-32768}
GRAIN=${GRAIN:-16384}
DATASETS=${DATASETS:-"data/dna_10M data/dna_50M"}
PLIST=${PLIST:-"1 2 4 8 12"}
REPS=${REPS:-5}

export OMP_PROC_BIND=close
export OMP_PLACES=cores

configs=("dc 0")
for P in $PLIST; do configs+=("par $P"); done

echo "dataset,algo,P,rep,seconds,maxrss_kb" > "$OUT"

# Warmup (discarded): one run per (dataset, config).
for ds in $DATASETS; do
    for c in "${configs[@]}"; do
        set -- $c
        if [ "$1" = "dc" ]; then
            ./bwt run dc "$ds" 0 "$LEAF" "$GRAIN" > /dev/null 2> /dev/null
        else
            OMP_NUM_THREADS="$2" ./bwt run par "$ds" 0 "$LEAF" "$GRAIN" > /dev/null 2> /dev/null
        fi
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
            algo=$1
            P=$2
            if [ "$algo" = "dc" ]; then
                /usr/bin/time -v ./bwt run dc "$ds" 0 "$LEAF" "$GRAIN" \
                    > /tmp/bwt_out.$$ 2> /tmp/bwt_err.$$ || true
            else
                OMP_NUM_THREADS="$P" /usr/bin/time -v ./bwt run par "$ds" 0 "$LEAF" "$GRAIN" \
                    > /tmp/bwt_out.$$ 2> /tmp/bwt_err.$$ || true
            fi
            sec=$(awk -F, 'NR==1{print $6}' /tmp/bwt_out.$$)
            rss=$(grep 'Maximum resident set size' /tmp/bwt_err.$$ | grep -oE '[0-9]+' | head -1)
            echo "$ds,$algo,$P,$rep,$sec,$rss" >> "$OUT"
        done
    done
done

rm -f /tmp/bwt_out.$$ /tmp/bwt_err.$$
echo "wrote $OUT"
