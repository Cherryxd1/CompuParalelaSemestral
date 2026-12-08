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
#
# Los CSV se actualizan por dataset, no se truncan: las filas de los datasets que
# esta corrida vuelve a medir se reemplazan y las de los demás se conservan. Así
# `PROF_DS="20M 30M" bash profiling/run_seq_profile.sh` completa lo que falta sin
# repetir 10M/50M.
#
# Coste de referencia (i7-1255U, WSL2): CLEAN_DEFAULT (4 datasets, 5 reps) ~8 min;
# PROFILE (4 datasets, 3 reps) ~5 min. Para completar sólo 20M/30M: ~5 min.
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p profiling/results

LEAF=${LEAF:-32768}
GRAIN=${GRAIN:-16384}
CLEAN_DS=${CLEAN_DS:-"10M 20M 30M 50M"}
PROF_DS=${PROF_DS:-"10M 20M 30M 50M"}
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

TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT

in_list() {  # $1=valor, resto=lista; 0 si está
    local v=$1 x
    shift
    for x in "$@"; do [ "$x" = "$v" ] && return 0; done
    return 1
}

# Reemplaza SÓLO las filas de los datasets que esta corrida va a medir. Antes se
# truncaba el CSV entero, así que completar 20M/30M obligaba a repetir 10M/50M.
# Ahora `PROF_DS="20M 30M" bash profiling/run_seq_profile.sh` agrega esos dos sin
# tocar los otros.
preserve_rows() {  # $1=archivo $2=lista de datasets (separados por coma) a descartar
    local file=$1 drop=$2
    [ -s "$file" ] || return 0
    awk -F, -v drop="$drop" '
        BEGIN { n = split(drop, a, ",") }
        NR == 1 { print; next }
        { for (i = 1; i <= n; i++) if ($1 == a[i]) next; print }
    ' "$file" > "$TMPD/keep.csv"
    cat "$TMPD/keep.csv" > "$file"
}

preserve_rows "$CLEAN_OUT" "$(IFS=,; echo "${CLEAN_ARR[*]}")"
preserve_rows "$PROF_OUT" "$(IFS=,; echo "${PROF_ARR[*]}")"
preserve_rows "$LEV_OUT" "$(IFS=,; echo "${PROF_ARR[*]}")"

[ -s "$CLEAN_OUT" ] || echo "dataset,rep,seconds,setup,build,finish,leaf,merge,root_merge,maxrss_kb" > "$CLEAN_OUT"
[ -s "$PROF_OUT" ] || echo "dataset,rep,total,setup,build,finish,leaf,merge,gap_setup,gap_binsearch,gap_extend,gap_write,n_leaves,n_merges,merges_gt_cutoff,merges_le_cutoff,cmp_calls,cmp_chars,cmp_max_chars,bterm_evals,bterm_true" > "$PROF_OUT"
[ -s "$LEV_OUT" ] || echo "dataset,rep,level,merges,avg_span,chars,time,pct" > "$LEV_OUT"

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

echo "== PROFILE warmup =="
for ds in "${PROF_ARR[@]}"; do prof_run "$ds" 0; done

# Unión de datasets, para que la fase medida recorra las dos listas juntas.
ALL_ARR=()
for ds in "${CLEAN_ARR[@]}" "${PROF_ARR[@]}"; do
    in_list "$ds" ${ALL_ARR[@]+"${ALL_ARR[@]}"} || ALL_ARR+=("$ds")
done

MAX_REP=$CLEAN_REPS
[ "$PROF_REPS" -gt "$MAX_REP" ] && MAX_REP=$PROF_REPS

echo "== timed: CLEAN y PROFILE INTERCALADOS (misma deriva térmica) =="
# Correr todas las reps CLEAN y después todas las PROFILE sesga el segundo
# build: la máquina se calienta, el TDP se recorta y el perfil parece caro.
# Medido en esta máquina, mismo binario y mismos datos: 10M dc pasó de 4.06 s
# (fase CLEAN) a 4.4-4.8 s (fase PROFILE) y el informe atribuyó la diferencia a
# `-DPROFILE`; el A/B directo da 2 %. Intercalando, los dos builds ven la misma
# temperatura y la diferencia que quede sí es del build.
for rep in $(seq 1 "$MAX_REP"); do
    if [ $((rep % 2)) -eq 1 ]; then
        order=("${ALL_ARR[@]}")
    else
        order=()
        for ((i = ${#ALL_ARR[@]} - 1; i >= 0; i--)); do order+=("${ALL_ARR[$i]}"); done
    fi
    for ds in "${order[@]}"; do
        if [ "$rep" -le "$CLEAN_REPS" ] && in_list "$ds" "${CLEAN_ARR[@]}"; then
            clean_run "$ds" "$rep"
        fi
        if [ "$rep" -le "$PROF_REPS" ] && in_list "$ds" "${PROF_ARR[@]}"; then
            prof_run "$ds" "$rep"
        fi
    done
done

echo "== DONE =="
echo "wrote $CLEAN_OUT $PROF_OUT $LEV_OUT"
