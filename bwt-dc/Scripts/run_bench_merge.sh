#!/usr/bin/env bash
# Microbenchmark de la fusión AISLADA, con al menos dos spans medidos.
#
# Por qué dos tamaños: el analizador mide s_in (speedup interno de la fusión) y lo
# necesita en el span del nivel que lo usa. Con un solo tamaño (5,000,000 = span
# 10M) el s_in se extrapola al merge raíz de 50M, que cuesta ~20 % más por carácter.
# Medir también 25,000,000 (span 50M) elimina esa extrapolación.
#
# Coste de referencia (i7-1255U, WSL2): ~3 min para los dos tamaños con REPS=5.
# Memoria: 25,000,000 usa ~1.3 GiB (un proceso a la vez).
#
# Salida: profiling/results/bench_merge.csv  (size,algo,P,rep,stage,seconds,blocks)
# Variables: SIZES=5000000,25000000  THREADS=1,2,4,8,12  REPS=5
#            GRAIN=<vacío>  BLOCKS_PER_THREAD=<vacío>
set -euo pipefail
cd "$(dirname "$0")/.."

SIZES=${SIZES:-5000000,25000000}   # tamaño de CADA mitad: 5M -> span 10M, 25M -> span 50M
THREADS=${THREADS:-1,2,4,8,12}
REPS=${REPS:-5}
GRAIN=${GRAIN:-}
BLOCKS_PER_THREAD=${BLOCKS_PER_THREAD:-}
OUT=${OUT:-profiling/results/bench_merge.csv}

die() { echo "ERROR: $*" >&2; exit 1; }
[[ "$REPS" =~ ^[0-9]+$ ]] && [ "$REPS" -ge 1 ] || die "REPS debe ser un entero >= 1 (recibido: '$REPS')"

mkdir -p "$(dirname "$OUT")"
make bench_merge >/dev/null || die "no se pudo compilar bench_merge"

EXTRA=()
[ -n "$GRAIN" ] && EXTRA+=(--grain "$GRAIN")
[ -n "$BLOCKS_PER_THREAD" ] && EXTRA+=(--blocks-per-thread "$BLOCKS_PER_THREAD")

echo "bench_merge: SIZES=$SIZES THREADS=$THREADS REPS=$REPS -> $OUT"
# bench_merge escribe su propia cabecera y aborta si merge_par != merge_seq.
./bench_merge --sizes "$SIZES" --threads "$THREADS" --reps "$REPS" ${EXTRA[@]+"${EXTRA[@]}"} > "$OUT"

rows=$(( $(wc -l < "$OUT") - 1 ))
sizes=$(awk -F, 'NR>1{print $1}' "$OUT" | sort -un | paste -sd, -)
echo "escrito: $OUT  ($rows filas; spans medidos: $(awk -v s="$sizes" 'BEGIN{n=split(s,a,","); for(i=1;i<=n;i++) printf "%s%s", (i>1?",":""), 2*a[i]}'))"
