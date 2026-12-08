#!/usr/bin/env bash
# Capacidad efectiva del KERNEL DE FUSIÓN (no del programa completo).
#
# Para qué: la cota por estructura del árbol (T_dc/T_inf ≈ 4.2x) y la capacidad de
# la máquina medida con `dc` (≈4.0x) coinciden. Con esos datos NO se puede afirmar
# que el techo lo ponga el árbol. Este experimento las separa:
#
#   capacidad_del_merge(P) ≈ capacidad_de_dc(P)  -> el techo es memoria/bandwidth
#                                                   y el modelo de árbol es redundante.
#   capacidad_del_merge(P) >> capacidad_de_dc(P)  -> hay margen que el árbol no
#                                                   aprovecha: el techo es estructura.
#
# Método: P procesos INDEPENDIENTES de `bench_merge` (una fusión secuencial de
# merge_seq cada uno), fijados a CPUs lógicas distintas, y
#   capacidad(P) = sum_i T1 / T_i     (T1 = tiempo de una copia sola)
# Igual que run_capacity.sh, pero midiendo la fusión y no el dc entero.
#
# Coste de referencia (i7-1255U, WSL2): SIZE=5000000, REPS=3, INNER=3 -> ~4 min.
# Memoria: SIZE=5000000 usa ~270 MiB por copia (P=12 -> ~3.2 GiB).
#          SIZE=25000000 usa ~1.3 GiB por copia (P=12 -> ~16 GiB): cuidado.
#
# Salida: profiling/results/merge_capacity.csv  (P,rep,copy,cpu,seconds)
# Variables: SIZE=5000000  PLIST="1 2 4 8 12"  REPS=3  INNER=3
#            PIN_BASE=0  TIMEOUT=600
set -euo pipefail
cd "$(dirname "$0")/.."

SIZE=${SIZE:-5000000}
PLIST=${PLIST:-"1 2 4 8 12"}
REPS=${REPS:-3}
INNER=${INNER:-3}
PIN_BASE=${PIN_BASE:-0}
TIMEOUT=${TIMEOUT:-600}
OUT=profiling/results/merge_capacity.csv

die() { echo "ERROR: $*" >&2; exit 1; }
NCPU=$(nproc)

[[ "$SIZE" =~ ^[0-9]+$ ]] && [ "$SIZE" -ge 1000 ] || die "SIZE debe ser un entero >= 1000 (recibido: '$SIZE')"
[[ "$REPS" =~ ^[0-9]+$ ]] && [ "$REPS" -ge 1 ] || die "REPS debe ser un entero >= 1 (recibido: '$REPS')"
[[ "$INNER" =~ ^[0-9]+$ ]] && [ "$INNER" -ge 1 ] || die "INNER debe ser un entero >= 1 (recibido: '$INNER')"
[[ "$PIN_BASE" =~ ^[0-9]+$ ]] || die "PIN_BASE debe ser un entero (recibido: '$PIN_BASE')"
command -v taskset >/dev/null 2>&1 || die "taskset no disponible: sin él las copias se reparten solas y la curva no mide contención real"
[ -x ./bench_merge ] || make bench_merge >/dev/null || die "no se pudo compilar bench_merge"

read -ra P_ARR <<< "$PLIST"
[ "${#P_ARR[@]}" -gt 0 ] || die "PLIST vacío"
for P in "${P_ARR[@]}"; do
    [[ "$P" =~ ^[0-9]+$ ]] || die "PLIST contiene un valor no numérico: '$P'"
done

TO=""
command -v timeout >/dev/null 2>&1 && TO="timeout $TIMEOUT"

mkdir -p profiling/results
echo "P,rep,copy,cpu,seconds" > "$OUT"
TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT

echo "capacidad del kernel de fusión: SIZE=$SIZE (span $((2 * SIZE))) PLIST='$PLIST' REPS=$REPS INNER=$INNER NCPU=$NCPU"

is_num() { [[ "$1" =~ ^[0-9]+([.][0-9]+)?$ ]]; }

# Una copia = INNER fusiones secuenciales; se publica su mediana. OMP_NUM_THREADS=1
# garantiza que la copia no abra un equipo OpenMP: aquí cada proceso es UNA hebra.
copy_median() {  # $1=archivo de salida de la copia
    awk -F, '$2 == "merge_seq" && $5 == "total" && $6 + 0 > 0 { print $6 }' "$1" 2>/dev/null |
        sort -g |
        awk '{ a[NR] = $1 } END { if (NR) print a[int((NR + 1) / 2)] }'
}

for rep in $(seq 1 "$REPS"); do
    for P in "${P_ARR[@]}"; do
        if [ $((PIN_BASE + P)) -gt "$NCPU" ]; then
            echo "  P=$P excede NCPU=$NCPU desde PIN_BASE=$PIN_BASE; omitido"
            continue
        fi
        pids=()
        for ((i = 0; i < P; i++)); do
            cpu=$((PIN_BASE + i))
            ( $TO taskset -c "$cpu" env OMP_NUM_THREADS=1 \
                ./bench_merge --sizes "$SIZE" --threads 1 --reps "$INNER" \
                > "$TMPD/m.$P.$i" 2>/dev/null ) &
            pids+=($!)
        done
        for p in "${pids[@]}"; do wait "$p" || true; done
        ok=0
        for ((i = 0; i < P; i++)); do
            sec=$(copy_median "$TMPD/m.$P.$i" || true)
            if is_num "$sec"; then
                echo "$P,$rep,$i,$((PIN_BASE + i)),$sec" >> "$OUT"
                ok=$((ok + 1))
            fi
        done
        if [ "$ok" -ne "$P" ]; then
            echo "  AVISO: P=$P rep=$rep sólo $ok/$P copias válidas; esa repetición se descarta en el análisis" >&2
        fi
        echo "  P=$P rep=$rep listo ($ok/$P)"
    done
done

rows=$(( $(wc -l < "$OUT") - 1 ))
echo "escrito: $OUT  ($rows filas)"
echo "compará esta curva con 'Capacidad efectiva de la CPU' del informe (capacity.csv, medida con dc)."
