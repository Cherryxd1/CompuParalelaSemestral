#!/usr/bin/env bash
# A/B del pinning: dc con taskset vs sin taskset, intercalados en la MISMA sesión,
# para respaldar con datos que fijar el CPU reduce la dispersión (y medir su efecto
# sobre la mediana).
#
# Salida: profiling/results/pin_ab.csv  (mode,rep,seconds)
# Variables: DS=10M  REPS=7  PIN_CPU=0  LEAF=32768  GRAIN=16384
#
# Rutas: el cd a $(dirname "$0")/.. deja el cwd en bwt-dc/, así que el script
# funciona igual si vive en Scripts/ o en profiling/.
set -euo pipefail
cd "$(dirname "$0")/.."

DS=${DS:-10M}
REPS=${REPS:-7}
PIN_CPU=${PIN_CPU:-0}
LEAF=${LEAF:-32768}
GRAIN=${GRAIN:-16384}
OUT=profiling/results/pin_ab.csv

die() { echo "ERROR: $*" >&2; exit 1; }

[ -x ./bwt ] || die "falta ./bwt (ejecutá: make bwt)"
[ -e "data/dna_$DS" ] || die "falta data/dna_$DS"
command -v taskset >/dev/null 2>&1 || die "taskset no disponible: el modo 'pinned' mediría lo mismo que 'free'"
[[ "$REPS" =~ ^[0-9]+$ ]] && [ "$REPS" -ge 1 ] || die "REPS debe ser un entero >= 1 (recibido: '$REPS')"
[[ "$PIN_CPU" =~ ^[0-9]+$ ]] || die "PIN_CPU debe ser un entero (recibido: '$PIN_CPU')"

mkdir -p profiling/results
echo "mode,rep,seconds" > "$OUT"

run() {  # $1 = pinned | free ; imprime los segundos (campo 6 del stdout de bwt)
    local out
    if [ "$1" = pinned ]; then
        out=$(taskset -c "$PIN_CPU" ./bwt run dc "data/dna_$DS" 0 "$LEAF" "$GRAIN" 2>/dev/null) \
            || die "falló 'bwt run dc' con taskset (CPU $PIN_CPU)"
    else
        out=$(./bwt run dc "data/dna_$DS" 0 "$LEAF" "$GRAIN" 2>/dev/null) \
            || die "falló 'bwt run dc' sin taskset"
    fi
    awk -F, 'NR==1{print $6}' <<< "$out"
}

is_num() { [[ "$1" =~ ^[0-9]+([.][0-9]+)?$ ]]; }

echo "A/B del pinning: DS=$DS REPS=$REPS PIN_CPU=$PIN_CPU"
run free >/dev/null   # warmup descartado

for rep in $(seq 1 "$REPS"); do
    if [ $((rep % 2)) -eq 1 ]; then modes=(pinned free); else modes=(free pinned); fi
    for m in "${modes[@]}"; do
        s=$(run "$m")
        is_num "$s" || die "segundos no numéricos en $m rep=$rep: '$s'"
        printf '%s,%s,%s\n' "$m" "$rep" "$s" >> "$OUT"
        echo "  $m rep=$rep ${s}s"
    done
done

rows=$(( $(wc -l < "$OUT") - 1 ))
echo "escrito: $OUT  ($rows corridas)"
[ "$rows" -eq $((REPS * 2)) ] || die "se esperaban $((REPS * 2)) filas y hay $rows"
