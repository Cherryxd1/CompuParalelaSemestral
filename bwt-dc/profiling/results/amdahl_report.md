
# Ley de Amdahl y ruta crítica: dc vs par

Responde cuatro preguntas con datos medidos: (1) cuánto pesa la fusión en el programa; (2) cuánto de ese peso es la extensión de la Ec. 3; (3) qué aceleración máxima permiten la estructura del árbol y la máquina; (4) si esas dos cotas son distinguibles con estos datos. No responde si esta implementación supera al artículo original (eso exige cotejar con la fuente) ni compara contra otras variantes.

Todos los números de este informe salen de un CSV de `profiling/results/`. Ningún modelo se imprime sin la medición que lo respalde: si falta el dato, la sección no se escribe y el hueco se declara en «Estado de datos».


## Estado de datos

| archivo | filas | estado | para qué |
|---|---|---|---|
| seq_clean.csv | 20 | ok | fases absolutas del dc (build limpio) |
| seq_prof.csv | 12 | ok | sub-fases de la fusión y contadores (-DPROFILE) |
| seq_levels.csv | 120 | ok | tiempo por nivel del árbol (-DPROFILE) |
| amdahl_runs.csv | 60 | ok | T_dc y T_par(P) bajo el mismo protocolo |
| amdahl_prefix.csv | 30 | ok | prefijo serial de la Etapa 2 |
| capacity.csv | 81 | ok | capacidad efectiva de la CPU (con dc) |
| merge_capacity.csv | 81 | ok | capacidad efectiva del kernel de fusión |
| pin_ab.csv | 14 | ok | A/B del pinning |
| bench_merge.csv | 360 | ok | speedup interno de la fusión (base merge_par(1)) |


## Dataset 10M


### 1. Parte crítica (fusión): frecuencia y costo

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_10M.svg)

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 4.408  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 2.835 / 64.3 % |
| **extensión Ec. 3 / % de T_dc** | 2.220 / 52.1 % |
| tiempo en hojas / % de T_dc | 1.490 / 33.8 % |
| fusión raíz / % de T_dc | 0.782 / 17.7 % |
| extensión del merge raíz / % de T_dc (aprox.) | 0.644 / 14.6 % |
| nº de fusiones (= nº de hojas − 1) | 511 |
| extensiones Ec. 3 (= iteraciones del bucle) | 44,999,625 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 49 |
| ns por extensión en el merge raíz (nivel 0 completo) | 159 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.6 / 0.0 / 81.1 / 13.5 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | -0.0045 / -0.2 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 10,000,001 | 5,000,000 | 0.794 | 159 | 79.4 | 28.0 % |
| 1 | 2 | 5,000,000 | 5,000,000 | 0.618 | 124 | 61.8 | 21.8 % |
| 2 | 4 | 2,500,000 | 5,000,000 | 0.340 | 68 | 34.0 | 12.0 % |
| 3 | 8 | 1,250,000 | 5,000,000 | 0.234 | 47 | 23.4 | 8.3 % |
| 4 | 16 | 625,000 | 5,000,000 | 0.197 | 39 | 19.7 | 7.0 % |
| 5 | 32 | 312,500 | 5,000,000 | 0.170 | 34 | 17.0 | 6.0 % |
| 6 | 64 | 156,250 | 5,000,000 | 0.161 | 32 | 16.1 | 5.7 % |
| 7 | 128 | 78,125 | 5,000,000 | 0.164 | 33 | 16.4 | 5.8 % |
| 8 | 256 | 39,063 | 5,000,000 | 0.158 | 32 | 15.8 | 5.6 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_10M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. Los tiempos se midieron con `-DPROFILE` y se normalizaron al merge del build limpio (factor 1.024); los valores sin normalizar son -2.3 % respecto a estos. El nivel 0 normalizado (0.794 s) y `root_merge` del build limpio (0.782 s) difieren +1.6 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0149 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 66.9 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | 0.199 | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | 5.01 | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.247 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 4.04 | denominador honesto de la eficiencia |

El f_s declarado y el medido difieren 13.4×: la Ley de Amdahl no está refutada, lo que estaba mal era el f_s. Con f_s = (setup+finish)/T_dc Amdahl predice 67× y se miden 3.95× con base par(1) (4.02× con base dc; la diferencia es el sobrecosto de par(1)). Ese contraste es el argumento del informe, no una tabla de modelo.

El f_s medido (0.199) y el equivalente de la capacidad (0.247) difieren 1.24×. No son el mismo objeto: el primero es el término serial de un ajuste de UN parámetro y el segundo es el límite de la máquina. La diferencia es la firma de que el término serial crece con P (ver el prefijo de la Etapa 2), algo que la forma clásica de Amdahl no puede representar.


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 1.308 |
| cota por span = T_dc / T_inf | 3.37x |
| fusión raíz como % de T_dc | 18.0 % |
| cota operativa = min(span, capacidad) | 3.37x |
| s_in medido (span del nivel 0) | P=2: 1.80x, P=4: 3.17x, P=8: 3.86x, P=12: 4.55x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 61.8 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | 0.0550 / 1.25 % |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.


### 5. Medido vs modelos (mismo protocolo)

| P | T_par (s) | dispersión min-max % | S vs dc | S: IC 95 % | E = S/P | Karp-Flatt (base par(1)) | T_par − T_dc/P (s) | S/capacidad | cota operativa | Amdahl con f_s declarado | M2 con P_eff | avisos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 6.966 | 6.2 | 1.02 | 0.98–1.04 | 1.02 | n/a | -0.12 | 1.02 | 1.00 | 1.00 | 1.61 | brecha dentro del ruido; cota por span omitida: otra sesión |
| 2 | 4.164 | 10.1 | 1.70 | 1.62–1.80 | 0.85 | 0.196 | 0.62 | 0.98 | 1.74 | 1.97 | 2.78 | dispersión 10 %; brecha dentro del ruido; cota por span omitida: otra sesión |
| 4 | 2.803 | 18.2 | 2.53 | 2.23–2.66 | 0.63 | 0.203 | 1.03 | 0.85 | 2.97 | 3.83 | 4.53 | dispersión 18 %; 15 % bajo la cota; cota por span omitida: otra sesión |
| 8 | 2.192 | 12.6 | 3.23 | 3.09–3.51 | 0.40 | 0.217 | 1.31 | 0.92 | 3.50 | 7.24 | 5.26 | dispersión 13 %; brecha dentro del ruido; cota por span omitida: otra sesión |
| 12 | 1.765 | 22.0 | 4.02 | 3.35–4.10 | 0.33 | 0.185 | 1.17 | 0.99 | 4.04 | 10.31 | 5.88 | dispersión 22 %; brecha dentro del ruido; cota por span omitida: otra sesión |

Sobrecosto de par(1) frente a dc: -1.7 % (dentro del ruido si |Δ| < dispersión). El Karp-Flatt usa par(1) como base.

Con P nominal, M2 daría 12.35x en P=12; eso excede la capacidad medida de la máquina (4.04) y por eso NO se usa como predicción ni se dibuja. Sólo se publica M2 con P_eff.

![Aceleración medida con su intervalo, cota operativa y M2 con capacidad medida](fig_amdahl_speedup_10M.svg)

![Eficiencia contra P nominal: baja porque P no es lo que la máquina entrega](fig_amdahl_eff_10M.svg)


## Dataset 20M


### 1. Parte crítica (fusión): frecuencia y costo

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_20M.svg)

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 10.776  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 7.742 / 71.8 % |
| **extensión Ec. 3 / % de T_dc** | 6.375 / 60.0 % |
| tiempo en hojas / % de T_dc | 2.918 / 27.1 % |
| fusión raíz / % de T_dc | 1.971 / 18.3 % |
| extensión del merge raíz / % de T_dc (aprox.) | 1.637 / 15.2 % |
| nº de fusiones (= nº de hojas − 1) | 1,023 |
| extensiones Ec. 3 (= iteraciones del bucle) | 99,999,242 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 64 |
| ns por extensión en el merge raíz (nivel 0 completo) | 196 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.7 / 0.0 / 83.5 / 10.7 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | 0.0019 / 0.0 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 20,000,001 | 10,000,000 | 1.960 | 196 | 98.0 | 25.3 % |
| 1 | 2 | 10,000,000 | 10,000,000 | 1.690 | 169 | 84.5 | 21.8 % |
| 2 | 4 | 5,000,000 | 10,000,000 | 1.257 | 126 | 62.9 | 16.2 % |
| 3 | 8 | 2,500,000 | 10,000,000 | 0.697 | 70 | 34.8 | 9.0 % |
| 4 | 16 | 1,250,000 | 10,000,000 | 0.466 | 47 | 23.3 | 6.0 % |
| 5 | 32 | 625,000 | 10,000,000 | 0.398 | 40 | 19.9 | 5.1 % |
| 6 | 64 | 312,500 | 10,000,000 | 0.334 | 33 | 16.7 | 4.3 % |
| 7 | 128 | 156,250 | 10,000,000 | 0.315 | 31 | 15.7 | 4.1 % |
| 8 | 256 | 78,125 | 10,000,000 | 0.316 | 32 | 15.8 | 4.1 % |
| 9 | 512 | 39,063 | 10,000,000 | 0.310 | 31 | 15.5 | 4.0 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_20M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. Los tiempos se midieron con `-DPROFILE` y se normalizaron al merge del build limpio (factor 1.012); los valores sin normalizar son -1.2 % respecto a estos. El nivel 0 normalizado (1.960 s) y `root_merge` del build limpio (1.971 s) difieren -0.5 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0132 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 75.7 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | n/a | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | n/a | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.247 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 4.04 | denominador honesto de la eficiencia |


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 3.403 |
| cota por span = T_dc / T_inf | 3.17x |
| fusión raíz como % de T_dc | 18.2 % |
| cota operativa = min(span, capacidad) | 3.17x |
| s_in medido (span del nivel 0) | P=2: 1.81x, P=4: 2.97x, P=8: 3.59x, P=12: 4.18x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 63.4 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | n/a / n/a |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.


## Dataset 30M


### 1. Parte crítica (fusión): frecuencia y costo

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_30M.svg)

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 17.929  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 13.130 / 73.2 % |
| **extensión Ec. 3 / % de T_dc** | 10.580 / 61.8 % |
| tiempo en hojas / % de T_dc | 4.585 / 25.6 % |
| fusión raíz / % de T_dc | 3.036 / 16.9 % |
| extensión del merge raíz / % de T_dc (aprox.) | 2.506 / 14.0 % |
| nº de fusiones (= nº de hojas − 1) | 1,023 |
| extensiones Ec. 3 (= iteraciones del bucle) | 149,999,176 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 71 |
| ns por extensión en el merge raíz (nivel 0 completo) | 198 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.9 / 0.0 / 84.4 / 9.7 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | 0.0016 / 0.0 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 30,000,001 | 15,000,000 | 2.969 | 198 | 99.0 | 22.6 % |
| 1 | 2 | 15,000,000 | 15,000,000 | 2.798 | 187 | 93.3 | 21.3 % |
| 2 | 4 | 7,500,000 | 15,000,000 | 2.328 | 155 | 77.6 | 17.7 % |
| 3 | 8 | 3,750,000 | 15,000,000 | 1.574 | 105 | 52.5 | 12.0 % |
| 4 | 16 | 1,875,000 | 15,000,000 | 0.800 | 53 | 26.7 | 6.1 % |
| 5 | 32 | 937,500 | 15,000,000 | 0.632 | 42 | 21.1 | 4.8 % |
| 6 | 64 | 468,750 | 15,000,000 | 0.555 | 37 | 18.5 | 4.2 % |
| 7 | 128 | 234,375 | 15,000,000 | 0.500 | 33 | 16.7 | 3.8 % |
| 8 | 256 | 117,188 | 15,000,000 | 0.490 | 33 | 16.3 | 3.7 % |
| 9 | 512 | 58,594 | 15,000,000 | 0.483 | 32 | 16.1 | 3.7 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_30M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. Los tiempos se midieron con `-DPROFILE` y se normalizaron al merge del build limpio (factor 1.047); los valores sin normalizar son -4.5 % respecto a estos. El nivel 0 normalizado (2.969 s) y `root_merge` del build limpio (3.036 s) difieren -2.2 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0112 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 89.3 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | n/a | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | n/a | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.247 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 4.04 | denominador honesto de la eficiencia |


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 5.438 |
| cota por span = T_dc / T_inf | 3.30x |
| fusión raíz como % de T_dc | 16.6 % |
| cota operativa = min(span, capacidad) | 3.30x |
| s_in medido (span del nivel 0) | P=2: 1.82x, P=4: 2.85x, P=8: 3.43x, P=12: 3.96x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 61.7 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | n/a / n/a |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.


## Dataset 50M


### 1. Parte crítica (fusión): frecuencia y costo

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_50M.svg)

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 33.492  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 25.641 / 76.6 % |
| **extensión Ec. 3 / % de T_dc** | 21.740 / 65.2 % |
| tiempo en hojas / % de T_dc | 7.505 / 22.4 % |
| fusión raíz / % de T_dc | 5.207 / 15.5 % |
| extensión del merge raíz / % de T_dc (aprox.) | 4.445 / 13.3 % |
| nº de fusiones (= nº de hojas − 1) | 2,047 |
| extensiones Ec. 3 (= iteraciones del bucle) | 274,998,219 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 79 |
| ns por extensión en el merge raíz (nivel 0 completo) | 209 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.9 / 0.0 / 85.2 / 8.9 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | -0.0023 / -0.0 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 50,000,001 | 25,000,000 | 5.215 | 209 | 104.3 | 20.3 % |
| 1 | 2 | 25,000,000 | 25,000,000 | 4.946 | 198 | 98.9 | 19.3 % |
| 2 | 4 | 12,500,000 | 25,000,000 | 4.370 | 175 | 87.4 | 17.0 % |
| 3 | 8 | 6,250,000 | 25,000,000 | 3.512 | 140 | 70.2 | 13.7 % |
| 4 | 16 | 3,125,000 | 25,000,000 | 2.180 | 87 | 43.6 | 8.5 % |
| 5 | 32 | 1,562,500 | 25,000,000 | 1.155 | 46 | 23.1 | 4.5 % |
| 6 | 64 | 781,250 | 25,000,000 | 1.031 | 41 | 20.6 | 4.0 % |
| 7 | 128 | 390,625 | 25,000,000 | 0.876 | 35 | 17.5 | 3.4 % |
| 8 | 256 | 195,313 | 25,000,000 | 0.790 | 32 | 15.8 | 3.1 % |
| 9 | 512 | 97,656 | 25,000,000 | 0.788 | 32 | 15.8 | 3.1 % |
| 10 | 1,024 | 48,828 | 25,000,000 | 0.776 | 31 | 15.5 | 3.0 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_50M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. Los tiempos se midieron con `-DPROFILE` y se normalizaron al merge del build limpio (factor 1.009); los valores sin normalizar son -0.9 % respecto a estos. El nivel 0 normalizado (5.215 s) y `root_merge` del build limpio (5.207 s) difieren +0.1 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0098 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 101.6 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | 0.201 | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | 4.97 | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.247 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 4.04 | denominador honesto de la eficiencia |

El f_s declarado y el medido difieren 20.5×: la Ley de Amdahl no está refutada, lo que estaba mal era el f_s. Con f_s = (setup+finish)/T_dc Amdahl predice 102× y se miden 3.76× con base par(1) (3.72× con base dc; la diferencia es el sobrecosto de par(1)). Ese contraste es el argumento del informe, no una tabla de modelo.

El f_s medido (0.201) y el equivalente de la capacidad (0.247) difieren 1.23×. No son el mismo objeto: el primero es el término serial de un ajuste de UN parámetro y el segundo es el límite de la máquina. La diferencia es la firma de que el término serial crece con P (ver el prefijo de la Etapa 2), algo que la forma clásica de Amdahl no puede representar.


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 9.754 |
| cota por span = T_dc / T_inf | 3.43x |
| fusión raíz como % de T_dc | 15.6 % |
| cota operativa = min(span, capacidad) | 3.43x |
| s_in medido (span del nivel 0) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 56.7 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | 0.3547 / 1.06 % |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.


### 5. Medido vs modelos (mismo protocolo)

| P | T_par (s) | dispersión min-max % | S vs dc | S: IC 95 % | E = S/P | Karp-Flatt (base par(1)) | T_par − T_dc/P (s) | S/capacidad | cota operativa | Amdahl con f_s declarado | M2 con P_eff | avisos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 48.498 | 9.0 | 0.99 | 0.92–1.00 | 0.99 | n/a | 0.51 | 0.99 | 1.00 | 1.00 | 1.43 | brecha dentro del ruido; cota por span omitida: otra sesión |
| 2 | 29.526 | 6.6 | 1.63 | 1.56–1.66 | 0.81 | 0.218 | 5.53 | 0.93 | 1.74 | 1.98 | 2.48 | 7 % bajo la cota; cota por span omitida: otra sesión |
| 4 | 19.508 | 15.1 | 2.46 | 2.17–2.51 | 0.61 | 0.203 | 7.51 | 0.83 | 2.97 | 3.89 | 4.00 | dispersión 15 %; 17 % bajo la cota; cota por span omitida: otra sesión |
| 8 | 14.505 | 6.7 | 3.31 | 3.22–3.44 | 0.41 | 0.199 | 8.51 | 0.94 | 3.50 | 7.48 | 4.63 | 6 % bajo la cota; cota por span omitida: otra sesión |
| 12 | 12.913 | 3.7 | 3.72 | 3.66–3.79 | 0.31 | 0.200 | 8.91 | 0.92 | 4.04 | 10.83 | 5.17 | 8 % bajo la cota; cota por span omitida: otra sesión |

Sobrecosto de par(1) frente a dc: +1.1 % (dentro del ruido si |Δ| < dispersión). El Karp-Flatt usa par(1) como base.

Con P nominal, M2 daría 10.71x en P=12; eso excede la capacidad medida de la máquina (4.04) y por eso NO se usa como predicción ni se dibuja. Sólo se publica M2 con P_eff.

![Aceleración medida con su intervalo, cota operativa y M2 con capacidad medida](fig_amdahl_speedup_50M.svg)

![Eficiencia contra P nominal: baja porque P no es lo que la máquina entrega](fig_amdahl_eff_50M.svg)


## Resumen de cotas

| dataset | T_dc (s) | f_s declarado | S_max declarado | f_s medido | cota por span | cota operativa |
|---|---|---|---|---|---|---|
| 10M | 4.408 | 0.0149 | 66.9 | 0.199 | 3.37x | 3.37x |
| 50M | 33.492 | 0.0098 | 101.6 | 0.201 | 3.43x | 3.43x |


## Capacidad efectiva de la CPU

| P | capacidad(P) | capacidad/P | tiempo por copia (s) | degradación por copia |
|---|---|---|---|---|
| 1 | 1.00 | 1.00 | 7.211 | 1.00 |
| 2 | 1.74 | 0.87 | 8.283 | 1.15 |
| 4 | 2.97 | 0.74 | 9.660 | 1.34 |
| 8 | 3.50 | 0.44 | 16.664 | 2.31 |
| 12 | 4.04 | 0.34 | 21.706 | 3.01 |

capacidad(P) = Σ_i T1/T_i con P copias INDEPENDIENTES de dc. Si la degradación por copia es grande, la máquina satura memoria mucho antes que núcleos, y cualquier speedup está acotado por capacidad(P), no por P.

| P | capacidad del KERNEL de fusión | capacidad de dc |
|---|---|---|
| 1 | 1.00 | 1.000 |
| 2 | 1.69 | 1.741 |
| 4 | 2.05 | 2.965 |
| 8 | 2.29 | 3.502 |
| 12 | 2.31 | 4.045 |

**La capacidad del kernel de fusión en P=12 (2.31x) es MUCHO MENOR que la de dc (4.04x)**: bastantes fusiones concurrentes saturan la memoria antes que los núcleos, así que el kernel no puede consumir toda la capacidad de la máquina. Esto acota las fusiones GRANDES; con `SIZE=5000000` el experimento caracteriza la raíz y los primeros niveles, que son el ~10 % de T_dc. El grueso del trabajo paralelo está en los niveles chicos, que sí entran en caché: para acotarlos hay que repetir con `SIZE=200000` o `SIZE=1000000`.


## El prefijo serial de la Etapa 2 crece con P

| dataset | P | prefijo serial (s) | × vs P=1 |
|---|---|---|---|
| 10M | 1 | 0.0259 | 1.00 |
| 10M | 2 | 0.0301 | 1.16 |
| 10M | 4 | 0.0331 | 1.28 |
| 10M | 8 | 0.0474 | 1.83 |
| 10M | 12 | 0.0550 | 2.13 |
| 50M | 1 | 0.1420 | 1.00 |
| 50M | 2 | 0.1985 | 1.40 |
| 50M | 4 | 0.2112 | 1.49 |
| 50M | 8 | 0.2771 | 1.95 |
| 50M | 12 | 0.3547 | 2.50 |

El prefijo es O(mL) y lo ejecuta una sola hebra por fusión, pero su costo sube con P porque la Etapa 1 paralela deja `gap` fuera de caché y el prefijo lo vuelve a leer desde DRAM. Un término serial que crece con P rompe la hipótesis de f_s constante de la Ley de Amdahl: hay que reportarlo, no promediarlo.


## A/B del pinning

| modo | n | mediana (s) | min | max | (max-min)/med % |
|---|---|---|---|---|---|
| pinned | 7 | 6.884 | 6.741 | 7.876 | 16.5 |
| free | 7 | 6.975 | 6.667 | 7.595 | 13.3 |

Dispersión con pinning 16.5 % vs sin pinning 13.3 % (misma sesión, orden alternado). Con n pequeño es indicativo, no una prueba estadística: el pinning NO se justifica como reductor de varianza con estos datos.


## Limitaciones que condicionan la lectura

- `P` son CPUs **lógicas consecutivas**, no núcleos físicos. En esta topología (0,1) son hermanos SMT del mismo núcleo, así que P=2 puede rendir ~1×. Por eso el denominador honesto es `capacidad(P)`, no P.

- El speedup interno de la fusión se mide contra `merge_par(P=1)`. La diferencia contra `merge_seq` es una diferencia de implementación (localidad de bloque), se informa aparte y NO se cuenta como speedup.

- `s_in` se mide en texto ACGT uniforme, no en ADN real: es un supuesto de transferencia.

- `merge_seq / merge_par(1)` por span: span 10,000,000 = 1.027×, span 50,000,000 = 1.009× (mayor que 1 = `merge_par(1)` es más rápido que `merge_seq`; es diferencia de implementación, no paralelismo).

- El build `-DPROFILE` es más lento que el limpio: los ns por extensión y los porcentajes de sub-fase llevan ese sesgo; los speedups S(P) no.

- No se verificó contra el paper: las afirmaciones sobre la «ruta crítica teórica del artículo» requieren citar página/ecuación de la fuente.


## Conclusiones

- 10M: la fusión es 64.3 % de T_dc y la extensión de la Ec. 3 52.1 %.

- 20M: la fusión es 71.8 % de T_dc y la extensión de la Ec. 3 60.0 %.

- 30M: la fusión es 73.2 % de T_dc y la extensión de la Ec. 3 61.8 %.

- 50M: la fusión es 76.6 % de T_dc y la extensión de la Ec. 3 65.2 %.

- Cota de referencia por dataset: se usa la de capacidad; la de span se informa pero no se compara con el speedup porque `seq_levels` es de otra sesión. Span medido: 10M: span 3.37x → cota usada 4.04x; 20M: span 3.17x → cota usada 4.04x; 30M: span 3.30x → cota usada 4.04x; 50M: span 3.43x → cota usada 4.04x (capacidad de la máquina: 4.04x).

- 10M en P=12: medido 4.02x con IC 95 % 3.35–4.10 frente a una cota de 4.04x. **La diferencia NO es distinguible del ruido**: no se puede afirmar que se haya alcanzado el límite. La cota por span (3.37x) se omite: `seq_levels` es de otra sesión; la cota usada es la capacidad efectiva, medida con el mismo protocolo que el speedup.

- 50M en P=12: medido 3.72x con IC 95 % 3.66–3.79 frente a una cota de 4.04x. La brecha es 8 % y queda fuera del intervalo: **aquí sí hay trabajo que el modelo no aprovecha**. La cota por span (3.43x) se omite: `seq_levels` es de otra sesión; la cota usada es la capacidad efectiva, medida con el mismo protocolo que el speedup.

- 10M: el costo por extensión (nivel completo) cae de 159 ns (span 10,000,001) a 32 ns (span 39,063), un factor 5.0. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- 20M: el costo por extensión (nivel completo) cae de 196 ns (span 20,000,001) a 31 ns (span 39,063), un factor 6.3. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- 30M: el costo por extensión (nivel completo) cae de 198 ns (span 30,000,001) a 32 ns (span 58,594), un factor 6.1. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- 50M: el costo por extensión (nivel completo) cae de 209 ns (span 50,000,001) a 31 ns (span 48,828), un factor 6.7. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- El kernel de fusión sólo alcanza 2.31x de capacidad frente a 4.04x de dc: **las fusiones grandes están limitadas por memoria**, no por núcleos. Esa medición usa spans de 5M, así que acota la raíz y los primeros niveles (~10 % de T_dc), no el grueso del trabajo paralelo, que ocurre en niveles chicos. Para acotar esos hay que repetir `run_merge_capacity.sh` con `SIZE=200000`.


## Avisos de validez

- 10M: el T_dc de amdahl_runs (7.089 s) difiere 60.8 % del de seq_clean (4.408 s): son sesiones distintas. Los speedups usan amdahl_runs y las fases usan seq_clean; con más de 10 % la cota por span (que sale de `seq_levels`) NO se usa y se compara sólo contra la capacidad, medida con el mismo protocolo que el speedup.

- 50M: el T_dc de amdahl_runs (47.985 s) difiere 43.3 % del de seq_clean (33.492 s): son sesiones distintas. Los speedups usan amdahl_runs y las fases usan seq_clean; con más de 10 % la cota por span (que sale de `seq_levels`) NO se usa y se compara sólo contra la capacidad, medida con el mismo protocolo que el speedup.
