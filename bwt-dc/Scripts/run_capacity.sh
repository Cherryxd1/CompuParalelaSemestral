#!/usr/bin/env bash
# Capacidad efectiva de la CPU para P hebras: lanza P copias INDEPENDIENTES de dc
# (una por CPU lógico) y mide cuánto se degrada cada una. Esta curva reemplaza a P
# en la Ley de Amdahl, porque un i7-1255U (2P+HT, 8E) no equivale a 12 núcleos
# idénticos. Incluye la contención real de memoria (el programa es limitado por
# latencia de DRAM).
#   capacidad(P) = sum_i T1 / T_i     (T1 = tiempo de una copia sola)
#
# Salida: profiling/results/capacity.csv  (P,rep,copy,cpu,seconds)
# Variables: DS=10M  PLIST="1 2 4 8 12"  REPS=3  PIN_BASE=0  TIMEOUT=900
#
# OJO con la memoria: DS=50M usa ~1.3 GiB por copia, así que P=12 necesita ~16 GiB.
# Con 11 GiB disponibles, deje DS=10M (12 x 268 MiB ~ 3,2 GiB).
#
# Rutas: el cd a $(dirname "$0")/.. deja el cwd en bwt-dc/, así que el script
# funciona igual si vive en Scripts/ o en profiling/.
set -euo pipefail
cd "$(dirname "$0")/.."

DS=${DS:-10M}
PLIST=${PLIST:-"1 2 4 8 12"}
REPS=${REPS:-3}
PIN_BASE=${PIN_BASE:-0}
LEAF=${LEAF:-32768}
GRAIN=${GRAIN:-16384}
TIMEOUT=${TIMEOUT:-900}
NCPU=$(nproc)
OUT=profiling/results/capacity.csv

die() { echo "ERROR: $*" >&2; exit 1; }

[ -x ./bwt ] || die "falta ./bwt (ejecutá: make bwt)"
[ -e "data/dna_$DS" ] || die "falta data/dna_$DS"
command -v taskset >/dev/null 2>&1 || die "taskset no disponible: sin él las copias se reparten solas y la curva no mide contención real"
[[ "$REPS" =~ ^[0-9]+$ ]] && [ "$REPS" -ge 1 ] || die "REPS debe ser un entero >= 1 (recibido: '$REPS')"
[[ "$PIN_BASE" =~ ^[0-9]+$ ]] || die "PIN_BASE debe ser un entero (recibido: '$PIN_BASE')"
[[ "$TIMEOUT" =~ ^[0-9]+$ ]] && [ "$TIMEOUT" -ge 1 ] || die "TIMEOUT debe ser un entero >= 1 (recibido: '$TIMEOUT')"
[[ "$LEAF" =~ ^[0-9]+$ ]] && [ "$LEAF" -ge 1 ] || die "LEAF debe ser un entero >= 1 (recibido: '$LEAF')"
[[ "$GRAIN" =~ ^[0-9]+$ ]] && [ "$GRAIN" -ge 1 ] || die "GRAIN debe ser un entero >= 1 (recibido: '$GRAIN')"

read -ra P_ARR <<< "$PLIST"
[ "${#P_ARR[@]}" -gt 0 ] || die "PLIST vacío"
for P in "${P_ARR[@]}"; do
    [[ "$P" =~ ^[0-9]+$ ]] || die "PLIST contiene un valor no numérico: '$P'"
done

# timeout opcional: una copia colgada no debe bloquear la campaña entera
TO=""
if command -v timeout >/dev/null 2>&1; then TO="timeout $TIMEOUT"; fi

mkdir -p profiling/results
echo "P,rep,copy,cpu,seconds" > "$OUT"
TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT

echo "capacidad efectiva: DS=$DS PLIST='$PLIST' REPS=$REPS PIN_BASE=$PIN_BASE NCPU=$NCPU"
./bwt run dc "data/dna_$DS" 0 "$LEAF" "$GRAIN" >/dev/null 2>&1 || die "el warmup falló: revisá ./bwt y data/dna_$DS"

is_num() { [[ "$1" =~ ^[0-9]+([.][0-9]+)?$ ]]; }

for rep in $(seq 1 "$REPS"); do
    for P in "${P_ARR[@]}"; do
        if [ $((PIN_BASE + P)) -gt "$NCPU" ]; then
            echo "  P=$P excede NCPU=$NCPU desde PIN_BASE=$PIN_BASE; omitido"
            continue
        fi
        pids=()
        for ((i = 0; i < P; i++)); do
            cpu=$((PIN_BASE + i))
            ( $TO taskset -c "$cpu" ./bwt run dc "data/dna_$DS" 0 "$LEAF" "$GRAIN" \
                > "$TMPD/o.$P.$i" 2>/dev/null ) &
            pids+=($!)
        done
        for p in "${pids[@]}"; do wait "$p" || true; done
        ok=0
        for ((i = 0; i < P; i++)); do
            sec=$(awk -F, 'NR==1{print $6}' "$TMPD/o.$P.$i" 2>/dev/null || true)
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
[ "$rows" -gt 0 ] || die "capacity.csv quedó vacío: ninguna copia produjo tiempos"
