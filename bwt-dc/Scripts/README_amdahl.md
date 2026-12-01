# Campaña Amdahl (dc vs par)

Los scripts viven en `Scripts/` y se ejecutan **desde `bwt-dc/`**. Cada `.sh` hace
`cd "$(dirname "$0")/.."`, así que da igual si los invocás como `Scripts/x.sh` o
`profiling/x.sh`; las salidas siempre van a `profiling/results/`.

## Qué hace cada script

| Script | Para qué sirve | Salida |
|---|---|---|
| `run_pin_ab.sh` | A/B del pinning en la MISMA sesión: `dc` con `taskset` vs sin él, orden alternado. Respalda con datos que fijar el CPU reduce la dispersión. | `pin_ab.csv` (`mode,rep,seconds`) |
| `run_capacity.sh` | Capacidad efectiva de la CPU: lanza P copias independientes de `dc`, una por CPU lógica, y mide cuánto se degrada cada una. `capacidad(P) = Σ T1/T_i`. Reemplaza a P nominal en Amdahl porque la CPU es híbrida. | `capacity.csv` (`P,rep,copy,cpu,seconds`) |
| `run_amdahl_campaign.sh` | Campaña principal: `dc`, `par P=1` y `par P>1` bajo el MISMO protocolo (mismo pinning, orden alternado, mediana de N). La etapa `-DPROFILE` mide `par_prefix` (Etapa 2 serial). | `amdahl_runs.csv`, `amdahl_prefix.csv`, `amdahl_meta.txt` |
| `bench_merge` (C++, no es script) | Microbenchmark aislado de la fusión: `merge_seq` vs `merge_par` sobre dos mitades ya ordenadas. | `bench_merge.csv` |
| `amdahl_analysis.py` | Informe: Amdahl M1, ruta crítica M2, Karp-Flatt, capacidad efectiva, A/B del pinning. Escribe markdown, HTML autocontenido y SVG. | `amdahl_report.{md,html}`, `fig_amdahl_*.svg`, `amdahl_table_*.csv` |

## Orden de ejecución

Requisito previo: `seq_clean.csv`, `seq_prof.csv`, `seq_levels.csv`
(de `bash profiling/run_seq_profile.sh`). El analizador **aborta** si falta
`seq_clean.csv`.

```bash
make bwt bwt_prof bench_merge          # 0. binarios
./bwt check                            #    sanidad (todo OK)

bash Scripts/run_pin_ab.sh             # 1. A/B del pinning        (~2 min)
bash Scripts/run_capacity.sh           # 2. capacidad efectiva     (~3 min)
VERIFY=1 bash Scripts/run_amdahl_campaign.sh   # 3. dc vs par      (~45 min)
./bench_merge --sizes 5000000 --threads 1,2,4,8,12 --reps 5 \
    > profiling/results/bench_merge.csv        # 4. fusión aislada (~2 min)
python3 Scripts/amdahl_analysis.py     # 5. informe
```

No ejecutes el paso 5 hasta ver `== DONE ==` del paso 3.

## Filas esperadas (para saber si terminó bien)

| Archivo | Filas de datos | Cuenta |
|---|---|---|
| `pin_ab.csv` | `REPS × 2` | 14 con el default (7) |
| `capacity.csv` | `REPS × Σ P` | 81 con `REPS=3`, `PLIST=1 2 4 8 12` (27 por repetición) |
| `amdahl_runs.csv` | `2 datasets × (1+5) configs × REPS` | 60 con los defaults |
| `amdahl_prefix.csv` | `2 datasets × 5 configs × PROF_REPS` | 30 con los defaults |

El paso 3 imprime al final `runs limpias registradas: N | ... | fallos: 0`. Si
`fallos` no es 0, revisá las líneas `FALLO` de arriba antes de analizar.

## Parámetros

Comunes: `LEAF=32768 GRAIN=16384`.
- `run_pin_ab.sh`: `DS=10M REPS=7 PIN_CPU=0`
- `run_capacity.sh`: `DS=10M PLIST="1 2 4 8 12" REPS=3 PIN_BASE=0 TIMEOUT=900`
- `run_amdahl_campaign.sh`: `DS="10M 50M" PLIST="1 2 4 8 12" REPS=5 PROF_REPS=3 PIN_MODE=pack PIN_BASE=0 VERIFY=0`
- `amdahl_analysis.py`: `RESULTS_DIR=<otra ruta>` (por defecto `profiling/results/`)

Los tres `.sh` usan **`PIN_BASE=0`**; no lo cambies entre los pasos 1 y 3.

## Límites que hay que declarar en el informe

- **`P` son CPUs lógicas consecutivas, no núcleos físicos.** Según la topología
  que reporta WSL2, `(0,1)` son hermanos SMT del mismo núcleo, así que `P=2`
  puede rendir ~1x. La curva `capacity.csv` es el denominador honesto.
- WSL2 no expone `lscpu -e` con MAXMHZ ni `/sys/.../cpufreq`: no se puede elegir
  un P-core por frecuencia, y la topología 6c/2t reportada no coincide con el
  i7-1255U real (2P+8E).
- **`DS=50M` en `run_capacity.sh` no cabe en RAM**: 12 copias × 1.3 GiB ≈ 16 GiB
  sobre 11 GiB. Dejalo en `10M`.
- **`bench_merge` debe correr con UN solo `--sizes`.** El speedup interno depende
  del tamaño del span; el analizador detecta varios tamaños y avisa, pero el
  diseño del experimento es de un tamaño (el span raíz de 10M).
- `par_prefix` es una **suma atómica global** de los prefijos seriales de todas
  las fusiones, no tiempo de ruta crítica. M2 lo suma como constante: sobreestima
  levemente el castigo serial (medido: 27 ms en P=1, 67 ms en P=12, sobre 10M).
- El speedup interno de la fusión se mide en texto ACGT uniforme, no en ADN real:
  es un supuesto de transferencia, no una medición sobre `dna_10M`.
