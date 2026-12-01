
# Ley de Amdahl y ruta crítica: dc vs par


## Dataset 10M


### 1. Parte crítica (fusión): frecuencia y costo

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 6.996 |
| tiempo en fusión (s) / % de T_dc | 4.121 / 58.9 % |
| tiempo en hojas (s) / % de T_dc | 2.746 / 39.3 % |
| fusión raíz (s) / % de T_dc | 0.979 / 14.0 % |
| nº de fusiones (frecuencia) | 511 |
| extensiones Ec. 3 = llamadas a rank (frecuencia) | 44,999,625 |
| costo por extensión (ns) [build PROFILE] | 75 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.6 / 0.0 / 76.6 / 16.1 |

Nota: la búsqueda binaria pesa casi 0 % del trabajo (una vez por fusión) pero domina la ruta crítica teórica del artículo; el trabajo real está en la extensión de la Ec. 3, que forma parte de la construcción del gap (Etapa 1).

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_10M.svg)


### 2. Modelo 1 (Amdahl clásico)

| Parámetro | Valor |
|---|---|
| f_s = (setup+finish)/T_dc | 0.0118 |
| S_max = 1/f_s | 85.1 |
| par_prefix (Etapa 2 serial, s) / % de T_dc | 0.0550 / 0.79 % |

S_max del clásico es muy alto y no explica el comportamiento: la limitación real es la estructura del árbol (Modelo 2).


### 3. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 1.627 |
| techo de aceleración de parsm = T_dc / T_inf | 4.30x |
| fusión raíz como % de T_dc | 13.5 % |
| speedup interno de la fusión usado | P=2: 2.12x, P=4: 3.52x, P=8: 4.54x, P=12: 5.31x  [bench_merge.csv (medido)] |


### 4. Medido vs modelos (mismo protocolo)

| P | T_par (s) | (max-min)/med % | S vs dc | S vs par(1) | E=S/P | Karp-Flatt | O(P)=T-Tdc/P | S/capacidad | Amdahl M1 | M2 nominal | M2 con P_eff | avisos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 6.966 | 6.2 | 1.02 | 1.00 | 1.02 | n/a | -0.12 | 1.02 | 1.00 | 1.01 | 1.01 |  |
| 2 | 4.164 | 10.1 | 1.70 | 1.67 | 0.85 | 0.196 | 0.62 | 0.98 | 1.98 | 1.99 | 1.74 | dispersión 10 % |
| 4 | 2.803 | 18.2 | 2.53 | 2.48 | 0.63 | 0.203 | 1.03 | 0.85 | 3.86 | 3.76 | 2.88 | dispersión 18 % |
| 8 | 2.192 | 12.6 | 3.23 | 3.18 | 0.40 | 0.217 | 1.31 | 0.92 | 7.39 | 6.45 | 3.34 | dispersión 13 % |
| 12 | 1.765 | 22.0 | 4.02 | 3.95 | 0.33 | 0.185 | 1.17 | 0.99 | 10.63 | 8.44 | 3.79 | dispersión 22 % |

Sobrecosto de par(1) frente a dc: -1.7 %.

![Aceleración medida (con rango min–max) frente a los modelos](fig_amdahl_speedup_10M.svg)

![Eficiencia de la versión paralela](fig_amdahl_eff_10M.svg)


## Dataset 20M


### 1. Parte crítica (fusión): frecuencia y costo

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 16.268 |
| tiempo en fusión (s) / % de T_dc | 10.775 / 66.2 % |
| tiempo en hojas (s) / % de T_dc | 5.353 / 32.9 % |
| fusión raíz (s) / % de T_dc | 2.332 / 14.3 % |
| nº de fusiones (frecuencia) | n/a |
| extensiones Ec. 3 = llamadas a rank (frecuencia) | n/a |
| costo por extensión (ns) [build PROFILE] | n/a |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | n/a / n/a / n/a / n/a |

Nota: la búsqueda binaria pesa casi 0 % del trabajo (una vez por fusión) pero domina la ruta crítica teórica del artículo; el trabajo real está en la extensión de la Ec. 3, que forma parte de la construcción del gap (Etapa 1).


### 2. Modelo 1 (Amdahl clásico)

| Parámetro | Valor |
|---|---|
| f_s = (setup+finish)/T_dc | 0.0105 |
| S_max = 1/f_s | 95.4 |
| par_prefix (Etapa 2 serial, s) / % de T_dc | n/a / n/a % |

S_max del clásico es muy alto y no explica el comportamiento: la limitación real es la estructura del árbol (Modelo 2).


## Dataset 30M


### 1. Parte crítica (fusión): frecuencia y costo

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 26.070 |
| tiempo en fusión (s) / % de T_dc | 17.510 / 67.2 % |
| tiempo en hojas (s) / % de T_dc | 8.298 / 31.8 % |
| fusión raíz (s) / % de T_dc | 3.545 / 13.6 % |
| nº de fusiones (frecuencia) | n/a |
| extensiones Ec. 3 = llamadas a rank (frecuencia) | n/a |
| costo por extensión (ns) [build PROFILE] | n/a |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | n/a / n/a / n/a / n/a |

Nota: la búsqueda binaria pesa casi 0 % del trabajo (una vez por fusión) pero domina la ruta crítica teórica del artículo; el trabajo real está en la extensión de la Ec. 3, que forma parte de la construcción del gap (Etapa 1).


### 2. Modelo 1 (Amdahl clásico)

| Parámetro | Valor |
|---|---|
| f_s = (setup+finish)/T_dc | 0.0090 |
| S_max = 1/f_s | 111.1 |
| par_prefix (Etapa 2 serial, s) / % de T_dc | n/a / n/a % |

S_max del clásico es muy alto y no explica el comportamiento: la limitación real es la estructura del árbol (Modelo 2).


## Dataset 50M


### 1. Parte crítica (fusión): frecuencia y costo

| Magnitud | Valor |
|---|---|
| T_dc (mediana, s) | 48.643 |
| tiempo en fusión (s) / % de T_dc | 34.340 / 70.6 % |
| tiempo en hojas (s) / % de T_dc | 13.817 / 28.4 % |
| fusión raíz (s) / % de T_dc | 6.216 / 12.8 % |
| nº de fusiones (frecuencia) | 2,047 |
| extensiones Ec. 3 = llamadas a rank (frecuencia) | 274,998,219 |
| costo por extensión (ns) [build PROFILE] | 102 |
| % del merge: gap_setup / búsq. binaria / extensión / escritura | 5.4 / 0.0 / 82.6 / 12.0 |

Nota: la búsqueda binaria pesa casi 0 % del trabajo (una vez por fusión) pero domina la ruta crítica teórica del artículo; el trabajo real está en la extensión de la Ec. 3, que forma parte de la construcción del gap (Etapa 1).

![Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial](fig_amdahl_levels_50M.svg)


### 2. Modelo 1 (Amdahl clásico)

| Parámetro | Valor |
|---|---|
| f_s = (setup+finish)/T_dc | 0.0086 |
| S_max = 1/f_s | 116.5 |
| par_prefix (Etapa 2 serial, s) / % de T_dc | 0.3547 / 0.73 % |

S_max del clásico es muy alto y no explica el comportamiento: la limitación real es la estructura del árbol (Modelo 2).


### 3. Modelo 2 (ruta crítica del árbol)

| Magnitud | Valor |
|---|---|
| ruta crítica con fusión serial T_inf (s) | 11.554 |
| techo de aceleración de parsm = T_dc / T_inf | 4.21x |
| fusión raíz como % de T_dc | 12.4 % |
| speedup interno de la fusión usado | P=2: 2.12x, P=4: 3.52x, P=8: 4.54x, P=12: 5.31x  [bench_merge.csv (medido)] |


### 4. Medido vs modelos (mismo protocolo)

| P | T_par (s) | (max-min)/med % | S vs dc | S vs par(1) | E=S/P | Karp-Flatt | O(P)=T-Tdc/P | S/capacidad | Amdahl M1 | M2 nominal | M2 con P_eff | avisos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 48.498 | 9.0 | 0.99 | 1.00 | 0.99 | n/a | 0.51 | 0.99 | 1.00 | 0.98 | 0.98 |  |
| 2 | 29.526 | 6.6 | 1.63 | 1.64 | 0.81 | 0.218 | 5.53 | 0.93 | 1.98 | 1.93 | 1.69 |  |
| 4 | 19.508 | 15.1 | 2.46 | 2.49 | 0.61 | 0.203 | 7.51 | 0.83 | 3.90 | 3.69 | 2.81 | dispersión 15 % |
| 8 | 14.505 | 6.7 | 3.31 | 3.34 | 0.41 | 0.199 | 8.51 | 0.94 | 7.55 | 6.43 | 3.27 |  |
| 12 | 12.913 | 3.7 | 3.72 | 3.76 | 0.31 | 0.200 | 8.91 | 0.92 | 10.96 | 8.48 | 3.72 |  |

Sobrecosto de par(1) frente a dc: +1.1 %.

![Aceleración medida (con rango min–max) frente a los modelos](fig_amdahl_speedup_50M.svg)

![Eficiencia de la versión paralela](fig_amdahl_eff_50M.svg)


## Resumen de techos

| dataset | T_dc (s) | f_s | S_max clásico | techo parsm (M2) |
|---|---|---|---|---|
| 10M | 6.996 | 0.0118 | 85.1 | 4.30x |
| 50M | 48.643 | 0.0086 | 116.5 | 4.21x |


## Capacidad efectiva de la CPU

| P | capacidad(P) (núcleos-P equivalentes) | capacidad/P |
|---|---|---|
| 1 | 1.00 | 1.00 |
| 2 | 1.74 | 0.87 |
| 4 | 2.97 | 0.74 |
| 8 | 3.50 | 0.44 |
| 12 | 4.04 | 0.34 |

capacidad(P) = suma de T1/T_i con P copias independientes de dc; incluye contención de memoria. Si capacidad(12) << 12, el límite de la eficiencia es de hardware (CPU híbrida), no del código.


## A/B del pinning

| modo | n | mediana (s) | min | max | (max-min)/med % |
|---|---|---|---|---|---|
| pinned | 7 | 6.884 | 6.741 | 7.876 | 16.5 |
| free | 7 | 6.975 | 6.667 | 7.595 | 13.3 |

Dispersión con pinning 16.5 % vs sin pinning 13.3 % (misma sesión, orden alternado). Con n pequeño es indicativo, no una prueba estadística.


## Avisos de validez

- Speedup interno de la fusión superlineal (P=2: 2.12x); el modelo lo trunca a P. Revisar la línea base de bench_merge.
