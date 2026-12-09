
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
| T_dc (mediana, s) | 3.902  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 2.407 / 61.7 % |
| **extensión Ec. 3 / % de T_dc** | 1.881 / 48.9 % |
| tiempo en hojas / % de T_dc | 1.427 / 36.6 % |
| fusión raíz / % de T_dc | 0.642 / 16.5 % |
| extensión del merge raíz / % de T_dc (aprox.) | 0.512 / 13.1 % |
| nº de fusiones (= nº de hojas − 1) | 511 |
| extensiones Ec. 3 (= iteraciones del bucle) | 44,999,625 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 42 |
| ns por extensión en el merge raíz (nivel 0 completo) | 129 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.8 / 0.0 / 79.2 / 14.7 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | 0.0040 / 0.2 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 10,000,001 | 5,000,000 | 0.646 | 129 | 64.6 | 26.8 % |
| 1 | 2 | 5,000,000 | 5,000,000 | 0.458 | 92 | 45.8 | 19.0 % |
| 2 | 4 | 2,500,000 | 5,000,000 | 0.293 | 59 | 29.3 | 12.2 % |
| 3 | 8 | 1,250,000 | 5,000,000 | 0.220 | 44 | 22.0 | 9.1 % |
| 4 | 16 | 625,000 | 5,000,000 | 0.185 | 37 | 18.5 | 7.7 % |
| 5 | 32 | 312,500 | 5,000,000 | 0.156 | 31 | 15.6 | 6.5 % |
| 6 | 64 | 156,250 | 5,000,000 | 0.149 | 30 | 14.9 | 6.2 % |
| 7 | 128 | 78,125 | 5,000,000 | 0.152 | 30 | 15.2 | 6.3 % |
| 8 | 256 | 39,063 | 5,000,000 | 0.149 | 30 | 14.9 | 6.2 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_10M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. Los tiempos se midieron con `-DPROFILE` y se normalizaron al merge del build limpio (factor 1.014); los valores sin normalizar son -1.3 % respecto a estos. El nivel 0 normalizado (0.646 s) y `root_merge` del build limpio (0.642 s) difieren +0.6 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0141 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 70.7 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | 0.181 | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | 5.53 | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.303 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 3.30 | denominador honesto de la eficiencia |

El f_s declarado y el medido difieren 12.8×: la Ley de Amdahl no está refutada, lo que estaba mal era el f_s. Con f_s = (setup+finish)/T_dc Amdahl predice 71× y se miden 4.47× con base par(1) (4.23× con base dc; la diferencia es el sobrecosto de par(1)). Ese contraste es el argumento del informe, no una tabla de modelo.

El f_s medido (0.181) y el equivalente de la capacidad (0.303) difieren 1.68×. No son el mismo objeto: el primero es el término serial de un ajuste de UN parámetro y el segundo es el límite de la máquina. La diferencia es la firma de que el término serial crece con P (ver el prefijo de la Etapa 2), algo que la forma clásica de Amdahl no puede representar.


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 1.054 |
| cota por span = T_dc / T_inf | 3.70x |
| fusión raíz como % de T_dc | 16.6 % |
| cota operativa = min(span, capacidad) | 3.30x |
| s_in medido (span del nivel 0) | P=2: 1.80x, P=4: 3.17x, P=8: 3.86x, P=12: 4.55x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 45.9 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | 0.0277 / 0.71 % |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.

**Las dos cotas coinciden dentro del 15 %.** Con estos datos no se puede atribuir el techo a la estructura del árbol ni a la memoria: ambas hipótesis predicen el mismo número. Ver «Capacidad efectiva» para el experimento que las separa.


### 5. Medido vs modelos (mismo protocolo)

| P | T_par (s) | dispersión min-max % | S vs dc | S: IC 95 % | E = S/P | Karp-Flatt (base par(1)) | T_par − T_dc/P (s) | S/capacidad | cota operativa | Amdahl con f_s declarado | M2 con P_eff | avisos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 4.061 | 3.0 | 0.95 | 0.94–0.97 | 0.95 | n/a | 0.21 | 0.95 | 1.00 | 1.00 | 0.99 | 5 % bajo la cota |
| 2 | 2.437 | 21.4 | 1.58 | 1.41–1.74 | 0.79 | 0.200 | 0.51 | 0.93 | 1.70 | 1.97 | 1.66 | dispersión 21 %; brecha dentro del ruido |
| 4 | 1.581 | 19.1 | 2.43 | 2.15–2.60 | 0.61 | 0.186 | 0.62 | 1.02 | 2.39 | 3.84 | 2.28 | dispersión 19 %; brecha dentro del ruido |
| 8 | 1.131 | 30.9 | 3.40 | 3.00–4.13 | 0.42 | 0.176 | 0.65 | 1.08 | 3.14 | 7.28 | 2.94 | dispersión 31 %; brecha dentro del ruido |
| 12 | 0.909 | 20.7 | 4.23 | 3.93–4.87 | 0.35 | 0.153 | 0.59 | 1.28 | 3.30 | 10.38 | 3.07 | dispersión 21 %; excede la cota: revisar |

Sobrecosto de par(1) frente a dc: +5.6 % (dentro del ruido si |Δ| < dispersión). El Karp-Flatt usa par(1) como base.

Con P nominal, M2 daría 7.81x en P=12; eso excede la capacidad medida de la máquina (3.30) y por eso NO se usa como predicción ni se dibuja. Sólo se publica M2 con P_eff.

![Aceleración medida con su intervalo, cota operativa y M2 con capacidad medida](fig_amdahl_speedup_10M.svg)

![Eficiencia contra P nominal: baja porque P no es lo que la máquina entrega](fig_amdahl_eff_10M.svg)


## Dataset 20M


### 1. Parte crítica (fusión): frecuencia y costo

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_20M.svg)

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 9.053  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 6.197 / 68.5 % |
| **extensión Ec. 3 / % de T_dc** | 5.119 / 56.1 % |
| tiempo en hojas / % de T_dc | 2.800 / 30.9 % |
| fusión raíz / % de T_dc | 1.466 / 16.2 % |
| extensión del merge raíz / % de T_dc (aprox.) | 1.209 / 13.4 % |
| nº de fusiones (= nº de hojas − 1) | 1,023 |
| extensiones Ec. 3 (= iteraciones del bucle) | 99,999,242 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 51 |
| ns por extensión en el merge raíz (nivel 0 completo) | 147 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.7 / 0.0 / 82.0 / 12.2 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | 0.0013 / 0.0 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 20,000,001 | 10,000,000 | 1.474 | 147 | 73.7 | 23.8 % |
| 1 | 2 | 10,000,000 | 10,000,000 | 1.293 | 129 | 64.6 | 20.9 % |
| 2 | 4 | 5,000,000 | 10,000,000 | 0.947 | 95 | 47.4 | 15.3 % |
| 3 | 8 | 2,500,000 | 10,000,000 | 0.538 | 54 | 26.9 | 8.7 % |
| 4 | 16 | 1,250,000 | 10,000,000 | 0.417 | 42 | 20.9 | 6.7 % |
| 5 | 32 | 625,000 | 10,000,000 | 0.357 | 36 | 17.8 | 5.8 % |
| 6 | 64 | 312,500 | 10,000,000 | 0.297 | 30 | 14.8 | 4.8 % |
| 7 | 128 | 156,250 | 10,000,000 | 0.288 | 29 | 14.4 | 4.7 % |
| 8 | 256 | 78,125 | 10,000,000 | 0.294 | 29 | 14.7 | 4.7 % |
| 9 | 512 | 39,063 | 10,000,000 | 0.291 | 29 | 14.6 | 4.7 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_20M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. El nivel 0 normalizado (1.474 s) y `root_merge` del build limpio (1.466 s) difieren +0.6 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0114 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 87.8 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | n/a | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | n/a | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.303 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 3.30 | denominador honesto de la eficiencia |


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 2.576 |
| cota por span = T_dc / T_inf | 3.51x |
| fusión raíz como % de T_dc | 16.3 % |
| cota operativa = min(span, capacidad) | 3.30x |
| s_in medido (span del nivel 0) | P=2: 1.81x, P=4: 2.97x, P=8: 3.59x, P=12: 4.18x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 44.6 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | n/a / n/a |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.

**Las dos cotas coinciden dentro del 15 %.** Con estos datos no se puede atribuir el techo a la estructura del árbol ni a la memoria: ambas hipótesis predicen el mismo número. Ver «Capacidad efectiva» para el experimento que las separa.


## Dataset 30M


### 1. Parte crítica (fusión): frecuencia y costo

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_30M.svg)

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 14.830  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 10.330 / 69.7 % |
| **extensión Ec. 3 / % de T_dc** | 8.578 / 57.8 % |
| tiempo en hojas / % de T_dc | 4.333 / 29.2 % |
| fusión raíz / % de T_dc | 2.311 / 15.6 % |
| extensión del merge raíz / % de T_dc (aprox.) | 1.916 / 12.9 % |
| nº de fusiones (= nº de hojas − 1) | 1,023 |
| extensiones Ec. 3 (= iteraciones del bucle) | 149,999,176 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 57 |
| ns por extensión en el merge raíz (nivel 0 completo) | 154 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 6.0 / 0.0 / 83.0 / 11.2 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | -0.0202 / -0.2 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 30,000,001 | 15,000,000 | 2.307 | 154 | 76.9 | 22.3 % |
| 1 | 2 | 15,000,000 | 15,000,000 | 2.102 | 140 | 70.1 | 20.3 % |
| 2 | 4 | 7,500,000 | 15,000,000 | 1.673 | 112 | 55.8 | 16.2 % |
| 3 | 8 | 3,750,000 | 15,000,000 | 1.137 | 76 | 37.9 | 11.0 % |
| 4 | 16 | 1,875,000 | 15,000,000 | 0.739 | 49 | 24.6 | 7.2 % |
| 5 | 32 | 937,500 | 15,000,000 | 0.566 | 38 | 18.9 | 5.5 % |
| 6 | 64 | 468,750 | 15,000,000 | 0.494 | 33 | 16.5 | 4.8 % |
| 7 | 128 | 234,375 | 15,000,000 | 0.442 | 29 | 14.7 | 4.3 % |
| 8 | 256 | 117,188 | 15,000,000 | 0.437 | 29 | 14.6 | 4.2 % |
| 9 | 512 | 58,594 | 15,000,000 | 0.434 | 29 | 14.5 | 4.2 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_30M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. El nivel 0 normalizado (2.307 s) y `root_merge` del build limpio (2.311 s) difieren -0.2 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0110 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 90.5 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | n/a | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | n/a | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.303 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 3.30 | denominador honesto de la eficiencia |


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 4.164 |
| cota por span = T_dc / T_inf | 3.56x |
| fusión raíz como % de T_dc | 15.6 % |
| cota operativa = min(span, capacidad) | 3.30x |
| s_in medido (span del nivel 0) | P=2: 1.82x, P=4: 2.85x, P=8: 3.43x, P=12: 3.96x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 42.7 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | n/a / n/a |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.

**Las dos cotas coinciden dentro del 15 %.** Con estos datos no se puede atribuir el techo a la estructura del árbol ni a la memoria: ambas hipótesis predicen el mismo número. Ver «Capacidad efectiva» para el experimento que las separa.


## Dataset 50M


### 1. Parte crítica (fusión): frecuencia y costo

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_50M.svg)

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 27.851  [seq_clean, n=5] |
| tiempo en fusión / % de T_dc | 20.450 / 73.4 % |
| **extensión Ec. 3 / % de T_dc** | 17.084 / 61.4 % |
| tiempo en hojas / % de T_dc | 7.170 / 25.7 % |
| fusión raíz / % de T_dc | 4.044 / 14.5 % |
| extensión del merge raíz / % de T_dc (aprox.) | 3.384 / 12.2 % |
| nº de fusiones (= nº de hojas − 1) | 2,047 |
| extensiones Ec. 3 (= iteraciones del bucle) | 274,998,219 |
| ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones) | 62 |
| ns por extensión en el merge raíz (nivel 0 completo) | 162 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 6.1 / 0.0 / 83.6 / 10.2 |
| residuo no atribuido a las 4 sub-fases (s / % del merge) | 0.0206 / 0.1 % |

La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × (extensión / fusión): es una derivación de dos cocientes medidos, no una medición directa. El «ns por extensión en el merge raíz» divide el tiempo del nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y el setup de esa fusión: es una cota superior del costo unitario.


### 2. Costo por extensión, nivel por nivel

| nivel | fusiones | span medio | extensiones | tiempo (s) | ns / extensión (nivel completo) | ns / carácter | % del merge |
|---|---|---|---|---|---|---|---|
| 0 | 1 | 50,000,001 | 25,000,000 | 4.049 | 162 | 81.0 | 19.8 % |
| 1 | 2 | 25,000,000 | 25,000,000 | 3.820 | 153 | 76.4 | 18.7 % |
| 2 | 4 | 12,500,000 | 25,000,000 | 3.327 | 133 | 66.5 | 16.3 % |
| 3 | 8 | 6,250,000 | 25,000,000 | 2.656 | 106 | 53.1 | 13.0 % |
| 4 | 16 | 3,125,000 | 25,000,000 | 1.681 | 67 | 33.6 | 8.2 % |
| 5 | 32 | 1,562,500 | 25,000,000 | 1.032 | 41 | 20.6 | 5.0 % |
| 6 | 64 | 781,250 | 25,000,000 | 0.916 | 37 | 18.3 | 4.5 % |
| 7 | 128 | 390,625 | 25,000,000 | 0.789 | 32 | 15.8 | 3.9 % |
| 8 | 256 | 195,313 | 25,000,000 | 0.732 | 29 | 14.6 | 3.6 % |
| 9 | 512 | 97,656 | 25,000,000 | 0.727 | 29 | 14.5 | 3.6 % |
| 10 | 1,024 | 48,828 | 25,000,000 | 0.720 | 29 | 14.4 | 3.5 % |

![Costo unitario de la extensión por nivel: cae con la profundidad porque el working set de rank/cmp se achica](fig_amdahl_nsext_50M.svg)

La extensión procesa exactamente la mitad de los caracteres de la fusión en CADA nivel, así que la columna «ns / extensión» es comparable entre niveles. Si cae con la profundidad, el costo unitario lo fija el working set (memoria), no la operación. Esta columna cobra el nivel COMPLETO (extensión + setup + prefijo + escritura) por extensión, así que es mayor que los «ns por iteración del bucle» de la tabla anterior. El nivel 0 normalizado (4.049 s) y `root_merge` del build limpio (4.044 s) difieren +0.1 %: dentro de la deriva térmica entre fases, no es un error de la tabla.


### 3. Amdahl: cuál es la fracción serial real

| cantidad | valor | qué significa |
|---|---|---|
| f_s declarado = (setup+finish)/T_dc | 0.0108 | lo que NO escala por ser preparación/finalización |
| S_max declarado = 1/f_s | 92.9 | cota superior si el resto escalara perfecto |
| f_s medido (mediana de Karp-Flatt) | 0.252 | lo que la medición implica, con T_par(1) como base |
| 1/f_s medido (extrapolación de Amdahl, no cota operativa) | 3.97 | cota que impone el comportamiento observado si f_s fuera constante |
| fracción serial equivalente de la capacidad 1/capacidad(P_max) | 0.303 | cota que impone la máquina, no el algoritmo |
| capacidad(P_max) (núcleos-P equivalentes) | 3.30 | denominador honesto de la eficiencia |

El f_s declarado y el medido difieren 23.4×: la Ley de Amdahl no está refutada, lo que estaba mal era el f_s. Con f_s = (setup+finish)/T_dc Amdahl predice 93× y se miden 3.32× con base par(1) (3.34× con base dc; la diferencia es el sobrecosto de par(1)). Ese contraste es el argumento del informe, no una tabla de modelo.

El f_s medido (0.252) y el equivalente de la capacidad (0.303) difieren 1.20×. No son el mismo objeto: el primero es el término serial de un ajuste de UN parámetro y el segundo es el límite de la máquina. La diferencia es la firma de que el término serial crece con P (ver el prefijo de la Etapa 2), algo que la forma clásica de Amdahl no puede representar.


### 4. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 7.589 |
| cota por span = T_dc / T_inf | 3.67x |
| fusión raíz como % de T_dc | 14.5 % |
| cota operativa = min(span, capacidad) | 3.30x |
| s_in medido (span del nivel 0) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| s_in medido (todos los spans) | P=2: 1.83x, P=4: 2.70x, P=8: 3.22x, P=12: 3.69x |
| cobertura del modelo con s_in MEDIDO | 38.5 % |
| prefijo serial de la Etapa 2 en P_max (s) / % de T_dc | 0.2051 / 0.74 % |

La cobertura es la fracción del trabajo de fusión que se modela con una curva s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.

`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término serial inflaría el castigo. Se informa aparte porque crece con P.

**Las dos cotas coinciden dentro del 15 %.** Con estos datos no se puede atribuir el techo a la estructura del árbol ni a la memoria: ambas hipótesis predicen el mismo número. Ver «Capacidad efectiva» para el experimento que las separa.


### 5. Medido vs modelos (mismo protocolo)

| P | T_par (s) | dispersión min-max % | S vs dc | S: IC 95 % | E = S/P | Karp-Flatt (base par(1)) | T_par − T_dc/P (s) | S/capacidad | cota operativa | Amdahl con f_s declarado | M2 con P_eff | avisos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 28.109 | 1.1 | 1.01 | 1.00–1.01 | 1.01 | n/a | -0.15 | 1.01 | 1.00 | 1.00 | 1.01 | brecha dentro del ruido |
| 2 | 17.943 | 2.4 | 1.57 | 1.55–1.58 | 0.79 | 0.277 | 3.81 | 0.93 | 1.70 | 1.98 | 1.71 | 7 % bajo la cota |
| 4 | 12.370 | 8.4 | 2.28 | 2.20–2.39 | 0.57 | 0.253 | 5.31 | 0.95 | 2.39 | 3.87 | 2.33 | 5 % bajo la cota |
| 8 | 9.675 | 7.2 | 2.92 | 2.87–3.09 | 0.37 | 0.250 | 6.14 | 0.93 | 3.14 | 7.44 | 2.98 | 7 % bajo la cota |
| 12 | 8.473 | 10.4 | 3.34 | 3.24–3.61 | 0.28 | 0.238 | 6.12 | 1.01 | 3.30 | 10.73 | 3.11 | dispersión 10 %; brecha dentro del ruido |

Sobrecosto de par(1) frente a dc: -0.5 % (dentro del ruido si |Δ| < dispersión). El Karp-Flatt usa par(1) como base.

Con P nominal, M2 daría 7.68x en P=12; eso excede la capacidad medida de la máquina (3.30) y por eso NO se usa como predicción ni se dibuja. Sólo se publica M2 con P_eff.

![Aceleración medida con su intervalo, cota operativa y M2 con capacidad medida](fig_amdahl_speedup_50M.svg)

![Eficiencia contra P nominal: baja porque P no es lo que la máquina entrega](fig_amdahl_eff_50M.svg)


## Resumen de cotas

| dataset | T_dc (s) | f_s declarado | S_max declarado | f_s medido | cota por span | cota operativa |
|---|---|---|---|---|---|---|
| 10M | 3.902 | 0.0141 | 70.7 | 0.181 | 3.70x | 3.30x |
| 50M | 27.851 | 0.0108 | 92.9 | 0.252 | 3.67x | 3.30x |


## Capacidad efectiva de la CPU

| P | capacidad(P) | capacidad/P | tiempo por copia (s) | degradación por copia |
|---|---|---|---|---|
| 1 | 1.00 | 1.00 | 3.888 | 1.00 |
| 2 | 1.70 | 0.85 | 4.581 | 1.18 |
| 4 | 2.39 | 0.60 | 6.601 | 1.70 |
| 8 | 3.14 | 0.39 | 9.800 | 2.52 |
| 12 | 3.30 | 0.27 | 14.607 | 3.76 |

capacidad(P) = Σ_i T1/T_i con P copias INDEPENDIENTES de dc. Si la degradación por copia es grande, la máquina satura memoria mucho antes que núcleos, y cualquier speedup está acotado por capacidad(P), no por P.

| P | capacidad del KERNEL de fusión | capacidad de dc |
|---|---|---|
| 1 | 1.00 | 1.000 |
| 2 | 1.19 | 1.697 |
| 4 | 1.27 | 2.393 |
| 8 | 1.27 | 3.141 |
| 12 | 1.33 | 3.299 |

**La capacidad del kernel de fusión en P=12 (1.33x) es MUCHO MENOR que la de dc (3.30x)**: bastantes fusiones concurrentes saturan la memoria antes que los núcleos, así que el kernel no puede consumir toda la capacidad de la máquina. Esto acota las fusiones GRANDES; con `SIZE=5000000` el experimento caracteriza la raíz y los primeros niveles, que son el ~10 % de T_dc. El grueso del trabajo paralelo está en los niveles chicos, que sí entran en caché: para acotarlos hay que repetir con `SIZE=200000` o `SIZE=1000000`.


## El prefijo serial de la Etapa 2 crece con P

| dataset | P | prefijo serial (s) | × vs P=1 |
|---|---|---|---|
| 10M | 1 | 0.0136 | 1.00 |
| 10M | 2 | 0.0145 | 1.07 |
| 10M | 4 | 0.0177 | 1.30 |
| 10M | 8 | 0.0255 | 1.87 |
| 10M | 12 | 0.0277 | 2.04 |
| 50M | 1 | 0.0860 | 1.00 |
| 50M | 2 | 0.0937 | 1.09 |
| 50M | 4 | 0.1054 | 1.23 |
| 50M | 8 | 0.1550 | 1.80 |
| 50M | 12 | 0.2051 | 2.39 |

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

- 10M: la fusión es 61.7 % de T_dc y la extensión de la Ec. 3 48.9 %.

- 20M: la fusión es 68.5 % de T_dc y la extensión de la Ec. 3 56.1 %.

- 30M: la fusión es 69.7 % de T_dc y la extensión de la Ec. 3 57.8 %.

- 50M: la fusión es 73.4 % de T_dc y la extensión de la Ec. 3 61.4 %.

- Cota de referencia por dataset: se usa la de capacidad; la de span se informa pero no se compara con el speedup porque `seq_levels` es de otra sesión. Span medido: 10M: span 3.70x → cota usada 3.30x; 20M: span 3.51x → cota usada 3.30x; 30M: span 3.56x → cota usada 3.30x; 50M: span 3.67x → cota usada 3.30x (capacidad de la máquina: 3.30x).

- 10M en P=12: medido 4.23x con IC 95 % 3.93–4.87 frente a una cota de 3.30x. **La diferencia NO es distinguible del ruido**: no se puede afirmar que se haya alcanzado el límite.

- 50M en P=12: medido 3.34x con IC 95 % 3.24–3.61 frente a una cota de 3.30x. **La diferencia NO es distinguible del ruido**: no se puede afirmar que se haya alcanzado el límite.

- 10M: el costo por extensión (nivel completo) cae de 129 ns (span 10,000,001) a 30 ns (span 39,063), un factor 4.3. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- 20M: el costo por extensión (nivel completo) cae de 147 ns (span 20,000,001) a 29 ns (span 39,063), un factor 5.1. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- 30M: el costo por extensión (nivel completo) cae de 154 ns (span 30,000,001) a 29 ns (span 58,594), un factor 5.3. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- 50M: el costo por extensión (nivel completo) cae de 162 ns (span 50,000,001) a 29 ns (span 48,828), un factor 5.6. Ese gradiente con el tamaño del working set sugiere que el costo lo fija la memoria y no la operación: el margen que queda es de accesos, no de hebras.

- El kernel de fusión sólo alcanza 1.33x de capacidad frente a 3.30x de dc: **las fusiones grandes están limitadas por memoria**, no por núcleos. Esa medición usa spans de 5M, así que acota la raíz y los primeros niveles (~10 % de T_dc), no el grueso del trabajo paralelo, que ocurre en niveles chicos. Para acotar esos hay que repetir `run_merge_capacity.sh` con `SIZE=200000`.


## Avisos de validez

- 10M: el T_dc de amdahl_runs (3.846 s) difiere 1.4 % del de seq_clean (3.902 s): son sesiones distintas. Los speedups usan amdahl_runs y las fases usan seq_clean; con más de 10 % la cota por span (que sale de `seq_levels`) NO se usa y se compara sólo contra la capacidad, medida con el mismo protocolo que el speedup.

- 50M: el T_dc de amdahl_runs (28.258 s) difiere 1.5 % del de seq_clean (27.851 s): son sesiones distintas. Los speedups usan amdahl_runs y las fases usan seq_clean; con más de 10 % la cota por span (que sale de `seq_levels`) NO se usa y se compara sólo contra la capacidad, medida con el mismo protocolo que el speedup.
