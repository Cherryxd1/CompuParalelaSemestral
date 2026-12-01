# BWT D&C profiling — measured data

All values are measured; nothing is estimated. Times in seconds (s), percentages in %, memory in MiB (1 MiB = 1024 KiB).

## 1. Wall-clock times (normal build, no -DPROFILE)

Protocol: 1 warmup discarded + 5 runs; median, min, max; OMP_PROC_BIND=close, OMP_PLACES=cores; peak RSS from `/usr/bin/time -v`.

| dataset | algo | P | median (s) | min (s) | max (s) | RSS median (MiB) | RSS max (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|
| gen:200000:4 | dc | 0 | 0.040719 | 0.040719 | 0.040719 | 8.8 | 8.8 |
| gen:200000:4 | par | 1 | 0.040799 | 0.040799 | 0.040799 | 8.9 | 8.9 |
| gen:200000:4 | par | 4 | 0.042122 | 0.042122 | 0.042122 | 8.9 | 8.9 |

## 2. Sequential phases (dc, -DPROFILE build)

Medians over 5 runs. `merge_seq` does **not** compute a prefix sum (it interleaves with an incremental index), so that row is *no aplica*.

| phase | gen:200000:4 s | gen:200000:4 % total |
|---|---:|---:|
| Preparación (encode/reserva) | 0.001393 | 3.38 |
| Hojas (ordenar + BWT) | 0.030342 | 73.60 |
| Fusión total | 0.009141 | 22.17 |
|   · gap setup (occ+C_L+inv+zero) | 0.000586 | 1.42 |
|   · búsqueda binaria inicial | 0.000004 | 0.01 |
|   · extensión Ec.3 | 0.006033 | 14.63 |
|   · escritura (interleave) | 0.002512 | 6.09 |
| Finalización | 0.000191 | 0.46 |
| Total (wall, algoritmo) | 0.041227 | 100.00 |

Sum checks (s):

| dataset | setup+build+finish | total | diff | leaf+merge | build | diff | gap_parts | merge | diff |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gen:200000:4 | 0.041068 | 0.041227 | -0.000159 | 0.039483 | 0.039484 | -0.000001 | 0.009135 | 0.009141 | -0.000006 |

Within-merge share (% of merge time):

| dataset | gap setup | binsearch | ext Ec.3 | write |
|---|---:|---:|---:|---:|
| gen:200000:4 | 6.41 | 0.04 | 66.00 | 27.48 |

## 3. Merge frequency (dc, -DPROFILE build)

| dataset | leaves | merges | leaves-1 | match | merges > task_cutoff | merges <= task_cutoff |
|---|---:|---:|---:|:---:|---:|---:|
| gen:200000:4 | 8 | 7 | 7 | yes | 0 | 7 |

Per tree level (root = 0), dc, medians over 5 runs:

### gen:200000:4

| level | merges | avg chunk (chars) | chars processed | time (s) | % of merge time |
|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 200001.0 | 200001 | 0.003099 | 33.91 |
| 1 | 2 | 100000.5 | 200001 | 0.002973 | 32.52 |
| 2 | 4 | 50000.2 | 200001 | 0.003069 | 33.57 |

Suffix comparisons (`cmp_suf`, dc) and term b:

| dataset | cmp calls | chars compared | avg chars/cmp | max chars/cmp | bterm evals | bterm true | bterm true % |
|---|---:|---:|---:|---:|---:|---:|---:|
| gen:200000:4 | 3528925 | 14644822 | 4.150 | 16 | 299996 | 19792 | 6.597 |

## 4. Amdahl (par, -DPROFILE build for phases; clean build for S(P))

Sequential components in par, medians over 5 runs, and % over T_dc (T_dc = median dc total from the -DPROFILE build):

| dataset | P | prep (s) | Etapa 2 prefix (s) | finalización (s) | prep % T_dc | prefix % T_dc | finish % T_dc | f = (prep+prefix+finish)/T_dc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gen:200000:4 | 1 | 0.001461 | 0.000071 | 0.000175 | 3.544 | 0.172 | 0.424 | 0.041405 |
| gen:200000:4 | 12 | 0.001538 | 0.000108 | 0.000306 | 3.731 | 0.262 | 0.742 | 0.047348 |

Observed speedup and Karp-Flatt from the clean build:

| dataset | P | T_dc (s) | T_par(P) (s) | S(P)=T_dc/T_par | e(P)=(1/S-1/P)/(1-1/P) |
|---|---:|---:|---:|---:|---:|
| gen:200000:4 | 1 | 0.040719 | 0.040799 | 0.9980 | n/a |
| gen:200000:4 | 2 | 0.040719 | n/a | n/a | n/a |
| gen:200000:4 | 4 | 0.040719 | 0.042122 | 0.9667 | 1.0459 |
| gen:200000:4 | 8 | 0.040719 | n/a | n/a | n/a |
| gen:200000:4 | 12 | 0.040719 | n/a | n/a | n/a |

## 6. Anomalies

No anomaly above the configured thresholds (>10% run spread; >1% phase-sum mismatch).

