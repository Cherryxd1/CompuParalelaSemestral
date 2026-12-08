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
| `run_bench_merge.sh` | Corre `bench_merge` con **dos spans** (5M y 25M mitades → span 10M y 50M) para que `s_in` no se extrapole al merge raíz. | `bench_merge.csv` |
| `run_merge_capacity.sh` | Capacidad efectiva del **kernel de fusión**: P procesos de `bench_merge`, `capacidad(P) = Σ T1/T_i`. Separa «techo por árbol» de «techo por memoria». | `merge_capacity.csv` (`P,rep,copy,cpu,seconds`) |
| `amdahl_analysis.py` | Informe: Amdahl M1, ruta crítica M2, Karp-Flatt, capacidad efectiva, A/B del pinning. Escribe markdown, HTML autocontenido y SVG. | `amdahl_report.{md,html}`, `fig_amdahl_*.svg`, `amdahl_table_*.csv` |
| `test_amdahl_analysis.py` | Fija las reglas de honestidad del analizador (línea base `merge_par(1)`, sin modelo sin medición, intervalos en vez de medianas). | — (exit 0) |

## Orden de ejecución

Requisito previo: `seq_clean.csv`, `seq_prof.csv`, `seq_levels.csv`
(de `bash profiling/run_seq_profile.sh`). El analizador **aborta** si falta
`seq_clean.csv`.

```bash
make bwt bwt_prof bench_merge          # 0. binarios
./bwt check                            #    sanidad (todo OK)

bash profiling/run_seq_profile.sh      #    perfiles secuenciales   (~13 min, 4 datasets)
bash Scripts/run_pin_ab.sh             # 1. A/B del pinning        (~2 min)
bash Scripts/run_capacity.sh           # 2. capacidad efectiva     (~3 min)
VERIFY=1 bash Scripts/run_amdahl_campaign.sh   # 3. dc vs par      (~45 min)
bash Scripts/run_bench_merge.sh        # 4. fusión aislada, 2 spans (~3 min)
bash Scripts/run_merge_capacity.sh     # 4b. capacidad del kernel  (~4 min)
python3 Scripts/amdahl_analysis.py     # 5. informe
```

**El informe se corre con `python3`, no con `python`.** En WSL sólo existe
`python3` (`python: command not found`); en PowerShell existe `python` pero no
`python3`. El script resuelve `profiling/results/` desde su propio `__file__`,
así que desde la raíz del repo también vale:

```bash
python bwt-dc/Scripts/amdahl_analysis.py     # PowerShell, raíz del repo
python3 bwt-dc/Scripts/amdahl_analysis.py    # WSL, raíz del repo
```

`run_seq_profile.sh` ya **no trunca** los CSV: reemplaza sólo las filas de los
datasets que vuelve a medir. Para completar los que falten sin repetir todo:

```bash
PROF_DS="20M 30M" bash profiling/run_seq_profile.sh   # ~5 min
```

No ejecutes el paso 5 hasta ver `== DONE ==` del paso 3.

## Filas esperadas (para saber si terminó bien)

| Archivo | Filas de datos | Cuenta |
|---|---|---|
| `pin_ab.csv` | `REPS × 2` | 14 con el default (7) |
| `capacity.csv` | `REPS × Σ P` | 81 con `REPS=3`, `PLIST=1 2 4 8 12` (27 por repetición) |
| `amdahl_runs.csv` | `2 datasets × (1+5) configs × REPS` | 60 con los defaults |
| `amdahl_prefix.csv` | `2 datasets × 5 configs × PROF_REPS` | 30 con los defaults |
| `bench_merge.csv` | `(1 seq + Σ P) × reps × 7 etapas` + cabecera | 180 por tamaño con `REPS=5` |
| `merge_capacity.csv` | `REPS × Σ P` | 81 con `REPS=3`, `PLIST=1 2 4 8 12` |

El paso 3 imprime al final `runs limpias registradas: N | ... | fallos: 0`. Si
`fallos` no es 0, revisá las líneas `FALLO` de arriba antes de analizar.

## Parámetros

Comunes: `LEAF=32768 GRAIN=16384`.
- `run_pin_ab.sh`: `DS=10M REPS=7 PIN_CPU=0`
- `run_capacity.sh`: `DS=10M PLIST="1 2 4 8 12" REPS=3 PIN_BASE=0 TIMEOUT=900`
- `run_amdahl_campaign.sh`: `DS="10M 50M" PLIST="1 2 4 8 12" REPS=5 PROF_REPS=3 PIN_MODE=pack PIN_BASE=0 VERIFY=0`
- `run_bench_merge.sh`: `SIZES=5000000,25000000 THREADS=1,2,4,8,12 REPS=5`
- `run_merge_capacity.sh`: `SIZE=5000000 PLIST="1 2 4 8 12" REPS=3 INNER=3 PIN_BASE=0`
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
- **`bench_merge` debe medir al menos dos spans** (mitades de 5M y 25M → span 10M
  y 50M). `s_in` depende del tamaño de la fusión: con un solo span, el analizador
  lo extrapola al merge raíz del dataset mayor y lo declara como extrapolación.
  Con dos, interpola en `log(span)`.
- `par_prefix` es una **suma atómica global** de los prefijos seriales de todas
  las fusiones, no tiempo de ruta crítica. M2 le asigna una fracción serial
  constante por nivel: sobreestima levemente el castigo serial (medido: 26 ms en
  P=1 y 55 ms en P=12 sobre 10M; 142 ms y 355 ms sobre 50M).
- **La máquina deriva entre sesiones.** Mismo binario (`bwt` del 26-nov) y mismos
  datos dieron `dc 10M` = 4.06 s en una sesión y 6.99 s en otra: 1.7x. Por eso el
  analizador **R8** no compara el speedup de `amdahl_runs` contra la cota por span
  de `seq_levels` si los dos `T_dc` difieren más de 10 %; en ese caso lo declara
  inconcluso. Para cerrar la comparación hay que medir `dc` y `par` en la MISMA
  sesión (`run_amdahl_campaign.sh` ya lo hace).
- **`run_seq_profile.sh` intercala CLEAN y PROFILE por dataset y repetición.**
  Antes corría todas las reps limpias y después todas las `-DPROFILE`; la segunda
  fase medía con la máquina ya caliente y el perfil parecía ~40-60 % más caro. El
  A/B directo (mismo estado) da 2 %. Con el orden viejo el residuo se atribuía a
  `-DPROFILE` y era deriva térmica.
- El speedup interno de la fusión se mide contra `merge_par(P=1)`, **no** contra
  `merge_seq`: `merge_par(1)` ya es ~8 % más rápido por la localidad de bloque de
  su Etapa 1, y usarlo como base produce un «superlineal» que no existe. La
  diferencia `merge_seq/merge_par(1)` se informa aparte como diferencia de
  implementación.
- El speedup interno de la fusión se mide en texto ACGT uniforme, no en ADN real:
  es un supuesto de transferencia, no una medición sobre `dna_10M`.
