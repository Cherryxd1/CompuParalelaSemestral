#!/usr/bin/env bash
# Campaña de medición para el análisis de Amdahl (dc vs par [vs parsm], MISMO protocolo).
#
# Por qué existe: run_clean_timings.sh no fija CPU para dc, mientras que la campaña
# secuencial sí (taskset). Mezclar ambas introduce una línea base distinta (dc 50M:
# 37,2 s en la Entrega 2 vs 48,6 s con pinning). Aquí dc, par P=1 y par P>1 se miden
# bajo la misma política de afinidad, intercalados y con la misma mediana.
#
# Salidas (profiling/results/):
#   amdahl_runs.csv    dataset,algo,P,rep,seconds,setup,build,finish,maxrss_kb,pin
#   amdahl_prefix.csv  build -DPROFILE de par: incluye par_prefix (Etapa 2 serial)
#   amdahl_meta.txt    entorno (commit, CPU, kernel, pinning) para reproducibilidad
#
# Variables (todas opcionales):
#   DS="10M 50M"  PLIST="1 2 4 8 12"  REPS=5  PROF_REPS=3  LEAF=32768  GRAIN=16384
#   PIN_MODE=pack|none  PIN_BASE=0   VERIFY=0|1
#   WITH_PARSM=0|1  (1: mide además parsm = árbol paralelo + merge_seq, mismo pinning que par)
#   OUT_TAG=""      (sufijo de los archivos de salida, p. ej. OUT_TAG=_parsm -> amdahl_runs_parsm.csv)
#     pack: dc y par P=1 en el CPU PIN_BASE; par P usa los CPU PIN_BASE..PIN_BASE+P-1
#     none: sin taskset (OMP_PLACES=cores), útil solo para comparar contra pack
#
# Rutas: el cd a $(dirname "$0")/.. deja el cwd en bwt-dc/, así que el script
# funciona igual si vive en Scripts/ o en profiling/.
#
# LIMITACIÓN CONOCIDA del pinning: "P CPUs" son CPUs LÓGICAS CONSECUTIVAS, no P
# núcleos físicos. Según la topología que reporta WSL2, (0,1) son hermanos SMT del
# mismo núcleo, así que P=2 puede rendir ~1x y no 2x. El eje P de este experimento
# es "CPUs lógicas", y capacity.csv es el denominador honesto.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p profiling/results

LEAF=${LEAF:-32768}
GRAIN=${GRAIN:-16384}
DS=${DS:-"10M 50M"}
PLIST=${PLIST:-"1 2 4 8 12"}
REPS=${REPS:-5}
PROF_REPS=${PROF_REPS:-3}
PIN_MODE=${PIN_MODE:-pack}
PIN_BASE=${PIN_BASE:-0}
VERIFY=${VERIFY:-0}
WITH_PARSM=${WITH_PARSM:-0}
OUT_TAG=${OUT_TAG:-}

read -ra DS_ARR <<< "$DS"
read -ra P_ARR <<< "$PLIST"
NCPU=$(nproc)
FAILED=0

die() { echo "ERROR: $*" >&2; exit 1; }

[ "${#DS_ARR[@]}" -gt 0 ] || die "DS vacío"
[ "${#P_ARR[@]}" -gt 0 ] || die "PLIST vacío"
for ds in "${DS_ARR[@]}"; do
    [ -e "data/dna_$ds" ] || die "falta data/dna_$ds"
done
for P in "${P_ARR[@]}"; do
    [[ "$P" =~ ^[0-9]+$ ]] || die "PLIST contiene un valor no numérico: '$P'"
done
[[ "$REPS" =~ ^[0-9]+$ ]] && [ "$REPS" -ge 1 ] || die "REPS debe ser un entero >= 1 (recibido: '$REPS')"
[[ "$PROF_REPS" =~ ^[0-9]+$ ]] && [ "$PROF_REPS" -ge 1 ] || die "PROF_REPS debe ser un entero >= 1 (recibido: '$PROF_REPS')"
[[ "$PIN_BASE" =~ ^[0-9]+$ ]] || die "PIN_BASE debe ser un entero (recibido: '$PIN_BASE')"
[[ "$LEAF" =~ ^[0-9]+$ ]] && [ "$LEAF" -ge 1 ] || die "LEAF debe ser un entero >= 1 (recibido: '$LEAF')"
[[ "$GRAIN" =~ ^[0-9]+$ ]] && [ "$GRAIN" -ge 1 ] || die "GRAIN debe ser un entero >= 1 (recibido: '$GRAIN')"
case "$WITH_PARSM" in
    0|1) ;;
    *) die "WITH_PARSM debe ser 0 o 1 (recibido: '$WITH_PARSM')" ;;
esac
[[ "$OUT_TAG" =~ ^[A-Za-z0-9_.-]*$ ]] || die "OUT_TAG solo admite letras, dígitos y _ . -"
case "$PIN_MODE" in
    pack|none) ;;
    *) die "PIN_MODE debe ser 'pack' o 'none' (recibido: '$PIN_MODE')" ;;
esac
[ -x /usr/bin/time ] || die "falta /usr/bin/time (paquete time): las fases y el RSS no se pueden capturar"

for b in bwt bwt_prof; do
    [ -x "./$b" ] || die "falta ./$b (make bwt bwt_prof)"
done
if [ "$PIN_MODE" = pack ] && ! command -v taskset >/dev/null 2>&1; then
    die "taskset no disponible; usa PIN_MODE=none"
fi

RUNS=profiling/results/amdahl_runs${OUT_TAG}.csv
PREF=profiling/results/amdahl_prefix${OUT_TAG}.csv
META=profiling/results/amdahl_meta${OUT_TAG}.txt

{
    echo "fecha:      $(date -Is)"
    echo "commit:     $(git rev-parse --short HEAD 2>/dev/null || echo n/a)"
    echo "kernel:     $(uname -r)"
    echo "cpu:        $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | xargs)"
    echo "nproc:      $NCPU"
    echo "pin_mode:   $PIN_MODE  pin_base=$PIN_BASE"
    echo "leaf/grain: $LEAF/$GRAIN"
    echo "datasets:   $DS   P: $PLIST   reps=$REPS prof_reps=$PROF_REPS  with_parsm=$WITH_PARSM"
    echo "flags:      $(grep -m1 '^CXXFLAGS' Makefile 2>/dev/null || echo n/a)"
    echo "dirty:      $(git status --porcelain 2>/dev/null | grep -c '^ M' || true) archivos modificados sin commit"
    echo "compilador: $(g++ --version | head -1)"
} > "$META"

# --- afinidad ---------------------------------------------------------------
pin_prefix() {  # $1 = P (0 = dc) -> comando taskset o vacío
    local P=$1
    if [ "$PIN_MODE" != pack ]; then echo ""; return; fi
    if [ "$P" -le 1 ]; then echo "taskset -c $PIN_BASE"
    else echo "taskset -c ${PIN_BASE}-$((PIN_BASE + P - 1))"; fi
}
omp_env() {  # $1 = P
    if [ "$PIN_MODE" = pack ]; then
        echo "OMP_NUM_THREADS=$1 OMP_PROC_BIND=close OMP_PLACES=threads"
    else
        echo "OMP_NUM_THREADS=$1 OMP_PROC_BIND=close OMP_PLACES=cores"
    fi
}

configs=("dc 0")
for P in "${P_ARR[@]}"; do
    if [ $((PIN_BASE + P)) -gt "$NCPU" ] && [ "$PIN_MODE" = pack ]; then
        echo "aviso: P=$P excede los CPU disponibles desde PIN_BASE=$PIN_BASE; se omite"
        continue
    fi
    configs+=("par $P")
    if [ "$WITH_PARSM" = 1 ]; then configs+=("parsm $P"); fi
done

TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT

if [ "$VERIFY" = 1 ]; then
    for ds in "${DS_ARR[@]}"; do
        echo "verify $ds"; ./bwt verify "data/dna_$ds" || { echo "verify FALLÓ"; exit 1; }
    done
fi

one_run() {  # $1=ds $2=algo $3=P $4=rep ; rep=0 -> warmup (no se registra)
    local ds=$1 algo=$2 P=$3 rep=$4 pin sec ph rss
    pin=$(pin_prefix "$P")
    if [ "$algo" = dc ]; then
        /usr/bin/time -v $pin ./bwt run dc "data/dna_$ds" 0 "$LEAF" "$GRAIN" \
            >"$TMPD/o" 2>"$TMPD/e" || true
    else
        env $(omp_env "$P") /usr/bin/time -v $pin ./bwt run "$algo" "data/dna_$ds" 0 "$LEAF" "$GRAIN" \
            >"$TMPD/o" 2>"$TMPD/e" || true
    fi
    # OJO: sin '|| true', un grep sin coincidencia aborta TODO el script por set -e.
    sec=$(awk -F, 'NR==1{print $6}' "$TMPD/o" 2>/dev/null || true)
    if ! [[ "$sec" =~ ^[0-9]+([.][0-9]+)?$ ]]; then
        echo "  FALLO $ds $algo P=$P rep=$rep (sin tiempo válido)" >&2
        FAILED=$((FAILED + 1))
        return 0
    fi
    ph=$(grep "^timing,$algo," "$TMPD/e" | head -1 | cut -d, -f3-5 || true)
    [ -n "$ph" ] || ph=",,"
    rss=$(grep 'Maximum resident set size' "$TMPD/e" | grep -oE '[0-9]+' | head -1 || true)
    [ -n "$rss" ] || rss=-1   # -1 = no medido, mantiene la columna numérica
    if [ "$rep" != 0 ]; then
        echo "$ds,$algo,$P,$rep,$sec,$ph,$rss,$PIN_MODE" >> "$RUNS"
    fi
    echo "  $ds $algo P=$P rep=$rep sec=$sec"
}

echo "dataset,algo,P,rep,seconds,setup,build,finish,maxrss_kb,pin" > "$RUNS"

echo "== warmup =="
for ds in "${DS_ARR[@]}"; do
    for c in "${configs[@]}"; do set -- $c; one_run "$ds" "$1" "$2" 0; done
done

echo "== tiempos limpios ($REPS reps, orden alternado) =="
for rep in $(seq 1 "$REPS"); do
    if [ $((rep % 2)) -eq 1 ]; then
        order=("${configs[@]}")
    else
        order=()
        for ((i = ${#configs[@]} - 1; i >= 0; i--)); do order+=("${configs[$i]}"); done
    fi
    for ds in "${DS_ARR[@]}"; do
        for c in "${order[@]}"; do set -- $c; one_run "$ds" "$1" "$2" "$rep"; done
    done
done

# --- Etapa 2 serial (par_prefix) con el build -DPROFILE --------------------
echo "dataset,algo,P,rep,total,setup,build,finish,leaf,merge,gap_setup,gap_binsearch,gap_extend,gap_write,n_leaves,n_merges,merges_gt_cutoff,merges_le_cutoff,cmp_calls,cmp_chars,cmp_max_chars,bterm_evals,bterm_true,par_prefix" > "$PREF"
echo "== par_prefix ($PROF_REPS reps) =="
for rep in $(seq 1 "$PROF_REPS"); do
    for ds in "${DS_ARR[@]}"; do
        for c in "${configs[@]}"; do
            set -- $c
            [ "$1" = par ] || continue
            P=$2; pin=$(pin_prefix "$P")
            env $(omp_env "$P") $pin ./bwt_prof prof par "data/dna_$ds" 0 "$LEAF" "$GRAIN" >"$TMPD/o" 2>/dev/null || true
            line=$(grep '^PROF,' "$TMPD/o" | head -1 | cut -d, -f9- || true)
            if [ -n "$line" ]; then
                nf=$(awk -F, '{print NF}' <<< "$line")
                if [ "$nf" -ne 20 ]; then
                    echo "  AVISO $ds par P=$P rep=$rep: la línea PROF tiene $nf campos tras el 8 (se esperaban 20: total..par_prefix)" >&2
                fi
                echo "$ds,par,$P,$rep,$line" >> "$PREF"
            else
                echo "  FALLO prof $ds par P=$P rep=$rep" >&2
                FAILED=$((FAILED + 1))
            fi
            echo "  prof $ds par P=$P rep=$rep"
        done
    done
done

echo "== DONE =="
echo "escrito: $RUNS  $PREF  $META"
nruns=$(( $(wc -l < "$RUNS") - 1 ))
npref=$(( $(wc -l < "$PREF") - 1 ))
echo "runs limpias registradas: $nruns  |  filas par_prefix: $npref  |  fallos: $FAILED"
[ "$FAILED" -eq 0 ] || echo "AVISO: hubo $FAILED corridas fallidas; revisá las líneas FALLO de arriba." >&2