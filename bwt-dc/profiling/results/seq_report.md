# Perfil del programa secuencial (BWT divide y venceras)

Tiempos en segundos (s), memoria en MiB (1 MiB = 1024 KiB). Mediana de 5 corridas (build limpio) y 3 (build -DPROFILE). Fases absolutas: build limpio (sin sesgo). Sub-fases y contadores: build -DPROFILE.

## 1. Desglose de fases (build limpio, sin sesgo)

| dataset | total (s) | setup (s) | hojas (s) | merge (s) | finish (s) | % setup | % hojas | % merge | % finish | RSS (MiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10M | 6.996 | 0.066 | 2.746 | 4.121 | 0.016 | 0.94 | 39.25 | 58.91 | 0.23 | 262.4 |
| 20M | 16.268 | 0.147 | 5.353 | 10.775 | 0.024 | 0.90 | 32.91 | 66.24 | 0.14 | 523.4 |
| 30M | 26.070 | 0.198 | 8.298 | 17.510 | 0.036 | 0.76 | 31.83 | 67.17 | 0.14 | 783.9 |
| 50M | 48.643 | 0.356 | 13.817 | 34.340 | 0.061 | 0.73 | 28.40 | 70.60 | 0.13 | 1303.7 |

Dispersion del total por dataset (5 corridas cronometradas, proceso fijado con `taskset`):

| dataset | min (s) | mediana (s) | max (s) | dispersion (max-min)/mediana |
|---|---:|---:|---:|---:|
| 10M | 6.860 | 6.996 | 7.337 | 6.83 % |
| 20M | 15.618 | 16.268 | 16.665 | 6.43 % |
| 30M | 25.029 | 26.070 | 26.481 | 5.57 % |
| 50M | 48.250 | 48.643 | 49.250 | 2.06 % |

Chequeo de consistencia (build limpio):

| dataset | setup+hojas+merge+finish | total | diff | hojas+merge | build | diff |
|---|---:|---:|---:|---:|---:|---:|
| 10M | 6.950 | 6.996 | -0.046 | 6.867 | 6.868 | -2.150e-04 |
| 20M | 16.299 | 16.268 | 0.031 | 16.128 | 16.120 | 0.008 |
| 30M | 26.043 | 26.070 | -0.027 | 25.808 | 25.847 | -0.039 |
| 50M | 48.574 | 48.643 | -0.069 | 48.157 | 48.261 | -0.104 |

![fases](fig_phases_stacked.svg)

![escalado](fig_scaling_lines.svg)

![costo por caracter](fig_perchar_lines.svg)

## 2. Sub-fases del merge (build -DPROFILE)

Porcentajes sobre el tiempo de merge del propio build -DPROFILE (consistente internamente).

| dataset | gap setup (s) | busqueda binaria (s) | extension Ec.3 (s) | escritura (s) | % gap | % bin | % ext | % esc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 10M | 0.246 | 0.001 | 3.378 | 0.709 | 5.57 | 0.03 | 76.55 | 16.06 |
| 50M | 1.835 | 0.004 | 28.102 | 4.073 | 5.39 | 0.01 | 82.59 | 11.97 |

![sub-fases merge](fig_merge_sub.svg)

## 3. Contadores (build -DPROFILE)

| dataset | hojas | merges | cmp llamadas | cmp chars | media chars/cmp | max chars/cmp | bterm eval | bterm true | % bterm true |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10M | 512 | 511 | 171,145,180 | 735,123,264 | 4.30 | 748 | 44,999,625 | 4,999,599 | 11.110 |
| 50M | 2,048 | 2,047 | 877,006,841 | 3,926,053,118 | 4.48 | 5,855 | 274,998,219 | 31,708,459 | 11.530 |

Chequeo: hojas - 1 == merges?  10M: OK; 50M: OK

![comparaciones](fig_cmp_line.svg)

## 4. Distribucion por nivel del arbol (build -DPROFILE)

### 10M

| nivel | merges | span medio (chars) | chars | tiempo (s) | % del merge |
|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 10,000,001 | 10,000,001 | 0.974 | 22.06 |
| 1 | 2 | 5,000,000 | 10,000,001 | 0.786 | 18.65 |
| 2 | 4 | 2,500,000 | 10,000,001 | 0.512 | 11.59 |
| 3 | 8 | 1,250,000 | 10,000,001 | 0.395 | 9.39 |
| 4 | 16 | 625,000 | 10,000,001 | 0.362 | 8.84 |
| 5 | 32 | 312,500 | 10,000,001 | 0.322 | 7.87 |
| 6 | 64 | 156,250 | 10,000,001 | 0.299 | 6.76 |
| 7 | 128 | 78,125 | 10,000,001 | 0.298 | 6.74 |
| 8 | 256 | 39,063 | 10,000,001 | 0.297 | 7.26 |

![niveles 10M](fig_levels_10M.svg)

### 50M

| nivel | merges | span medio (chars) | chars | tiempo (s) | % del merge |
|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 50,000,001 | 50,000,001 | 5.995 | 17.79 |
| 1 | 2 | 25,000,000 | 50,000,001 | 5.805 | 17.06 |
| 2 | 4 | 12,500,000 | 50,000,001 | 5.267 | 15.46 |
| 3 | 8 | 6,250,000 | 50,000,001 | 4.561 | 13.16 |
| 4 | 16 | 3,125,000 | 50,000,001 | 2.977 | 8.83 |
| 5 | 32 | 1,562,500 | 50,000,001 | 2.013 | 5.92 |
| 6 | 64 | 781,250 | 50,000,001 | 1.790 | 5.13 |
| 7 | 128 | 390,625 | 50,000,001 | 1.563 | 4.52 |
| 8 | 256 | 195,313 | 50,000,001 | 1.433 | 4.12 |
| 9 | 512 | 97,656 | 50,000,001 | 1.409 | 4.05 |
| 10 | 1,024 | 48,828 | 50,000,001 | 1.382 | 4.01 |

![niveles 50M](fig_levels_50M.svg)

## 5. Escalado (build limpio)

| dataset | n (bytes) | total (s) | total (ns/char) | hojas (ns/char) | merge (ns/char) |
|---|---:|---:|---:|---:|---:|
| 10M | 10,000,000 | 6.996 | 699.594 | 274.593 | 412.142 |
| 20M | 20,000,000 | 16.268 | 813.376 | 267.670 | 538.751 |
| 30M | 30,000,000 | 26.070 | 868.988 | 276.607 | 583.672 |
| 50M | 50,000,000 | 48.643 | 972.862 | 276.340 | 686.800 |

