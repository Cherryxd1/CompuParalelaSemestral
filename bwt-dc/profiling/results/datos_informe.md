# Datos y resultados para el informe — BWT divide-and-conquer (dc vs par)

> **Origen:** extraído directamente de los CSV crudos de `profiling/results/` (no del informe), usando las mismas medianas que `amdahl_analysis.py`. Es la fuente de verdad para redactar el informe.
>
> **Cómo leerlo:** cada sección tiene el dato, qué significa y qué NO se puede afirmar. La sección 11 corrige el marco de §3/§4 del informe actual (ver sección 16).

---

## 1. Entorno experimental

| Ítem | Valor |
|---|---|
| CPU | Intel i7-1255U (2 P + 8 E con SMT = 12 hilos lógicos) |
| Sistema | WSL2 sobre Windows 11 |
| `nproc` | 12 |
| RAM | ~11 GiB |
| Compilador | g++ 13.3.0, `-O3 -march=native` |
| Datasets | prefijos de ADN real (`head -c N data/dna`): 10M, 20M, 30M, 50M bases |
| Medición | `steady_clock` **dentro** del programa (excluye carga del proceso) |
| Sub-fases | build `-DPROFILE` (`bwt_prof`) |
| Pinning | `taskset -c PIN_CPU` (default CPU 0) |
| RSS | `/usr/bin/time -v` |

**Límite de WSL2:** `lscpu -e` no expone `MAXMHZ` ni `/sys/.../cpufreq`, así que los núcleos P y E **no** se pueden distinguir ni fijar por frecuencia. Los 12 CPUs lógicos se midieron equivalentes (mismo `dc` 10M en todos). El pinning sólo elimina migración, no selecciona un núcleo rápido.

## 2. Tabla de cifras canónicas

Usar SOLO estos números en el cuerpo del informe. El resto del documento los respalda.

| Magnitud | 10M | 20M | 30M | 50M |
|---|---|---|---|---|
| T_dc secuencial, s (`seq_clean`) | 4.408 | 10.776 | 17.929 | 33.492 |
| tiempo en merge, s | 2.835 | 7.742 | 13.130 | 25.641 |
| merge / T_dc | 64.3 % | 71.8 % | 73.2 % | 76.6 % |
| tiempo en hojas, s | 1.490 | 2.918 | 4.585 | 7.505 |
| setup+finish, s | 0.066 | 0.142 | 0.201 | 0.330 |
| extensiones Ec.3 (iteraciones) | 44999625 | 99999242 | 149999176 | 274998219 |
| n.º fusiones | 511 | 1023 | 1023 | 2047 |
| speedup P=12 base par(1) | 3.95× | n/a | n/a | 3.76× |
| speedup P=12 base dc | 4.02× | n/a | n/a | 3.72× |
| capacidad máquina `capacity(12)` | 4.04× | 4.04× | 4.04× | 4.04× |
| f_s declarado `(setup+finish)/T_dc` | 0.0149 | 0.0132 | 0.0112 | 0.0098 |
| f_s Karp-Flatt nominal P=12 | 0.185 | n/a | n/a | 0.200 |
| f_s Karp-Flatt ajustado capacidad | 0.008 | n/a | n/a | 0.025 |
| speedup sólo-árbol `T_dc/T_inf` | 3.45× | 3.20× | 3.45× | 3.46× |

> `n/a` = no medido. **20M y 30M no tienen corrida `par`** (`amdahl_runs` sólo tiene 10M y 50M): de ellos sólo se reporta el perfil secuencial y la cota de árbol, no speedup.

## 3. Perfil secuencial por fases — `seq_clean.csv`

Mediana de n=5 repeticiones por dataset.

| dataset | T_dc (s) | setup | build | finish | leaf (s) | merge (s) | root_merge (s) | merge % | hoja % | RSS máx (KB) |
|---|---|---|---|---|---|---|---|---|---|---|
| 10M | 4.408 | 0.0563 | 4.341 | 0.0096 | 1.490 | 2.835 | 0.782 | 64.3 % | 33.8 % | 268432 |
| 20M | 10.776 | 0.1226 | 10.648 | 0.0198 | 2.918 | 7.742 | 1.971 | 71.8 % | 27.1 % | 535876 |
| 30M | 17.929 | 0.1732 | 17.737 | 0.0276 | 4.585 | 13.130 | 3.036 | 73.2 % | 25.6 % | 802624 |
| 50M | 33.492 | 0.2864 | 33.159 | 0.0432 | 7.505 | 25.641 | 5.207 | 76.6 % | 22.4 % | 1335080 |

**Qué significa:** el merge es el 64–77 % del tiempo secuencial y crece con el tamaño. La hoja cae del 34 % al 22 %. El merge es, de lejos, la parte crítica.

## 4. Sub-fases del merge — `seq_prof.csv` (`-DPROFILE`, n=3)

| dataset | gap_setup (s) | gap_binsearch (s) | gap_extend (s) | gap_write (s) | % merge: setup/bin/ext/write |
|---|---|---|---|---|---|
| 10M | 0.1535 | 0.00079 | 2.220 | 0.3686 | 5.6 % / 0.0 % / 81.1 % / 13.5 % |
| 20M | 0.4369 | 0.00148 | 6.375 | 0.8184 | 5.7 % / 0.0 % / 83.5 % / 10.7 % |
| 30M | 0.7383 | 0.00164 | 10.580 | 1.2139 | 5.9 % / 0.0 % / 84.4 % / 9.7 % |
| 50M | 1.4969 | 0.00312 | 21.740 | 2.2706 | 5.9 % / 0.0 % / 85.2 % / 8.9 % |

| dataset | n_leaves | n_merges | cmp_calls | cmp_chars | bterm_evals | bterm_true |
|---|---|---|---|---|---|---|
| 10M | 512 | 511 | 171145180 | 735123264 | 44999625 | 4999599 |
| 20M | 1024 | 1023 | 342341010 | 1470625762 | 99999242 | 11915323 |
| 30M | 1024 | 1023 | 535482901 | 2401240071 | 149999176 | 21108939 |
| 50M | 2048 | 2047 | 877006841 | 3926053118 | 274998219 | 31708459 |

**Qué significa:** la extensión de la Ec. 3 domina el merge (81–85 %). `gap_binsearch` es ~0.04 % **legítimamente**: `count_less()` es una búsqueda binaria O(log m) por fusión, no un defecto de medición. Tras intercalar CLEAN y PROFILE, estas sub-fases coinciden con `seq_clean` dentro del 5 % (ver sección 14).

## 5. Desglose por nivel — `seq_levels.csv` (mediana de 3 reps)

### 10M

| nivel | fusiones | span medio | chars | tiempo (s) | % del merge | ns/carácter |
|---|---|---|---|---|---|---|
| 0 | 1 | 10000001 | 10000001 | 0.776 | 27.4 % | 77.6 |
| 1 | 2 | 5000000 | 10000001 | 0.603 | 21.3 % | 60.3 |
| 2 | 4 | 2500000 | 10000001 | 0.332 | 11.7 % | 33.2 |
| 3 | 8 | 1250000 | 10000001 | 0.229 | 8.1 % | 22.9 |
| 4 | 16 | 625000 | 10000001 | 0.193 | 6.8 % | 19.3 |
| 5 | 32 | 312500 | 10000001 | 0.166 | 5.9 % | 16.6 |
| 6 | 64 | 156250 | 10000001 | 0.157 | 5.5 % | 15.7 |
| 7 | 128 | 78125 | 10000001 | 0.160 | 5.6 % | 16.0 |
| 8 | 256 | 39063 | 10000001 | 0.154 | 5.4 % | 15.4 |

### 20M

| nivel | fusiones | span medio | chars | tiempo (s) | % del merge | ns/carácter |
|---|---|---|---|---|---|---|
| 0 | 1 | 20000001 | 20000001 | 1.936 | 25.0 % | 96.8 |
| 1 | 2 | 10000000 | 20000001 | 1.669 | 21.6 % | 83.5 |
| 2 | 4 | 5000000 | 20000001 | 1.242 | 16.0 % | 62.1 |
| 3 | 8 | 2500000 | 20000001 | 0.688 | 8.9 % | 34.4 |
| 4 | 16 | 1250000 | 20000001 | 0.460 | 5.9 % | 23.0 |
| 5 | 32 | 625000 | 20000001 | 0.393 | 5.1 % | 19.6 |
| 6 | 64 | 312500 | 20000001 | 0.330 | 4.3 % | 16.5 |
| 7 | 128 | 156250 | 20000001 | 0.311 | 4.0 % | 15.5 |
| 8 | 256 | 78125 | 20000001 | 0.312 | 4.0 % | 15.6 |
| 9 | 512 | 39063 | 20000001 | 0.306 | 4.0 % | 15.3 |

### 30M

| nivel | fusiones | span medio | chars | tiempo (s) | % del merge | ns/carácter |
|---|---|---|---|---|---|---|
| 0 | 1 | 30000001 | 30000001 | 2.835 | 21.6 % | 94.5 |
| 1 | 2 | 15000000 | 30000001 | 2.672 | 20.3 % | 89.1 |
| 2 | 4 | 7500000 | 30000001 | 2.223 | 16.9 % | 74.1 |
| 3 | 8 | 3750000 | 30000001 | 1.502 | 11.4 % | 50.1 |
| 4 | 16 | 1875000 | 30000001 | 0.764 | 5.8 % | 25.5 |
| 5 | 32 | 937500 | 30000001 | 0.603 | 4.6 % | 20.1 |
| 6 | 64 | 468750 | 30000001 | 0.530 | 4.0 % | 17.7 |
| 7 | 128 | 234375 | 30000001 | 0.477 | 3.6 % | 15.9 |
| 8 | 256 | 117188 | 30000001 | 0.468 | 3.6 % | 15.6 |
| 9 | 512 | 58594 | 30000001 | 0.462 | 3.5 % | 15.4 |

### 50M

| nivel | fusiones | span medio | chars | tiempo (s) | % del merge | ns/carácter |
|---|---|---|---|---|---|---|
| 0 | 1 | 50000001 | 50000001 | 5.168 | 20.2 % | 103.4 |
| 1 | 2 | 25000000 | 50000001 | 4.902 | 19.1 % | 98.0 |
| 2 | 4 | 12500000 | 50000001 | 4.331 | 16.9 % | 86.6 |
| 3 | 8 | 6250000 | 50000001 | 3.481 | 13.6 % | 69.6 |
| 4 | 16 | 3125000 | 50000001 | 2.161 | 8.4 % | 43.2 |
| 5 | 32 | 1562500 | 50000001 | 1.145 | 4.5 % | 22.9 |
| 6 | 64 | 781250 | 50000001 | 1.022 | 4.0 % | 20.4 |
| 7 | 128 | 390625 | 50000001 | 0.868 | 3.4 % | 17.4 |
| 8 | 256 | 195313 | 50000001 | 0.783 | 3.1 % | 15.7 |
| 9 | 512 | 97656 | 50000001 | 0.781 | 3.0 % | 15.6 |
| 10 | 1024 | 48828 | 50000001 | 0.769 | 3.0 % | 15.4 |

**Qué significa:** el nivel 0 (fusión raíz) es ~15 % del merge y ~12 % de T_dc. El costo unitario (ns/carácter) cae con la profundidad porque el working set se achica: los niveles chicos entran en caché. Esa caída es la firma de que el techo es **memoria**.

## 6. Speedup dc vs par — `amdahl_runs.csv` (sólo 10M y 50M)

**Base honesta = `par(P=1)`**, no `dc`: `par(1)` ya es la misma ruta paralela con 1 hebra, así que aísla el efecto de añadir hebras. `dc` es ~1 % más rápido que `par(1)`; medir contra `dc` infla el speedup.

### 10M  (T_dc = 7.089 s, T_par(1) = 6.966 s)

| P | T_par (s) | speedup vs par(1) | speedup vs dc | RSS (KB) |
|---|---|---|---|---|
| 1 | 6.966 | 1.00× | 1.02× | 268748 |
| 2 | 4.164 | 1.67× | 1.70× | 269924 |
| 4 | 2.803 | 2.48× | 2.53× | 270480 |
| 8 | 2.192 | 3.18× | 3.23× | 272148 |
| 12 | 1.765 | 3.95× | 4.02× | 271900 |

### 50M  (T_dc = 47.985 s, T_par(1) = 48.498 s)

| P | T_par (s) | speedup vs par(1) | speedup vs dc | RSS (KB) |
|---|---|---|---|---|
| 1 | 48.498 | 1.00× | 0.99× | 1335376 |
| 2 | 29.526 | 1.64× | 1.63× | 1342680 |
| 4 | 19.508 | 2.49× | 2.46× | 1353640 |
| 8 | 14.505 | 3.34× | 3.31× | 1371960 |
| 12 | 12.913 | 3.76× | 3.72× | 1380352 |

**20M y 30M:** sin datos `par`. No inventar speedup para ellos.

## 7. Prefijo serial de la Etapa 2 — `amdahl_prefix.csv`

`par_prefix` es la suma global (atómica) de los prefijos seriales de todas las fusiones. **No** es el trabajo serial de una ruta crítica; se informa aparte.

| dataset | P | par_prefix (s) | × vs P=1 | % de T_par(P) |
|---|---|---|---|---|
| 10M | 1 | 0.0259 | 1.00× | 0.37 % |
| 10M | 2 | 0.0301 | 1.16× | 0.72 % |
| 10M | 4 | 0.0331 | 1.28× | 1.18 % |
| 10M | 8 | 0.0474 | 1.83× | 2.16 % |
| 10M | 12 | 0.0550 | 2.13× | 3.12 % |
| 50M | 1 | 0.1420 | 1.00× | 0.29 % |
| 50M | 2 | 0.1985 | 1.40× | 0.67 % |
| 50M | 4 | 0.2112 | 1.49× | 1.08 % |
| 50M | 8 | 0.2771 | 1.95× | 1.91 % |
| 50M | 12 | 0.3547 | 2.50× | 2.75 % |

**Qué significa:** crece ~2× de P=1 a P=12, pero sigue siendo sólo **~3 % de T_par**. No explica la diferencia entre `f_s` declarado (~1 %) y el nominal (20 %).

## 8. Capacidad efectiva de la máquina — `capacity.csv`

`capacidad(P) = Σ_i T1/T_i` con P copias **independientes** de `dc` (mediana de reps). Es el paralelismo que la máquina entrega de verdad; reemplaza a P nominal.

| P | capacidad(P) | capacidad/P | tiempo por copia (s) | degradación por copia |
|---|---|---|---|---|
| 1 | 1.00× | 1.00 | 7.211 | 1.00 |
| 2 | 1.74× | 0.87 | 8.283 | 1.15 |
| 4 | 2.97× | 0.74 | 9.660 | 1.34 |
| 8 | 3.50× | 0.44 | 16.664 | 2.31 |
| 12 | 4.04× | 0.34 | 21.706 | 3.01 |

**Qué significa:** con 12 copias cada una tarda ~3.0× más que sola → saturación de memoria. El techo real es **4.04×**, no 12×.

## 9. Capacidad del KERNEL de fusión — `merge_capacity.csv`

Mide sólo el kernel de merge (spans de 5M = fusiones grandes) con P copias concurrentes.

| P | capacidad kernel | capacidad dc |
|---|---|---|
| 1 | 1.00× | 1.00× |
| 2 | 1.69× | 1.74× |
| 4 | 2.05× | 2.97× |
| 8 | 2.29× | 3.50× |
| 12 | 2.31× | 4.04× |

**Qué significa:** el kernel de fusión grande alcanza sólo **~2.3×** frente a **4.04×** de `dc` → las fusiones GRANDES están limitadas por memoria, no por núcleos. **Cuidado:** con spans de 5M esto acota la raíz y los primeros niveles (~10–15 % de T_dc), **no** el grueso del trabajo paralelo (niveles chicos, que entran en caché).

## 10. Speedup interno de la fusión — `bench_merge.csv` (spans 5M y 25M)

Speedup de UNA fusión aislada: base `merge_par(1)`.

### span = 5,000,000 caracteres

| P | merge_par (s) | speedup vs par(1) |
|---|---|---|
| 1 | 0.6712 | 1.00× |
| 2 | 0.3734 | 1.80× |
| 4 | 0.2117 | 3.17× |
| 8 | 0.1739 | 3.86× |
| 12 | 0.1474 | 4.55× |

`merge_seq / merge_par(1)` = 1.027 (diferencia de implementación, no speedup).

### span = 25,000,000 caracteres

| P | merge_par (s) | speedup vs par(1) |
|---|---|---|
| 1 | 4.3108 | 1.00× |
| 2 | 2.3502 | 1.83× |
| 4 | 1.5971 | 2.70× |
| 8 | 1.3373 | 3.22× |
| 12 | 1.1691 | 3.69× |

`merge_seq / merge_par(1)` = 1.009 (diferencia de implementación, no speedup).

**Qué significa:** una fusión grande escala hasta ~2.3× (memoria). `merge_par(1)` ya es más rápido que `merge_seq` — por eso la base correcta es `par(1)`, no `seq`.

**Límite:** solo se midieron spans de 5M y 25M. En el Modelo 2, todo span < 5M reusa la curva de 5M (extrapolación). Declararlo.

## 11. Análisis de Amdahl honesto

### 11.1 f_s declarado vs medido

| dataset | f_s declarado | S_max declarado = 1/f_s | f_s Karp-Flatt nominal P=12 | f_s ajustado a capacidad |
|---|---|---|---|---|
| 10M | 0.0149 | 66.9× | 0.185 | 0.008 |
| 50M | 0.0098 | 101.6× | 0.200 | 0.025 |

### 11.2 Karp-Flatt por P (nominal vs ajustado)

**10M**

| P | S medido | KF nominal (P) | capacidad(P) | KF ajustado (P_eff) |
|---|---|---|---|---|
| 2 | 1.67× | 0.196 | 1.74× | 0.055 |
| 4 | 2.48× | 0.203 | 2.97× | 0.098 |
| 8 | 3.18× | 0.217 | 3.50× | 0.041 |
| 12 | 3.95× | 0.185 | 4.04× | 0.008 |

**50M**

| P | S medido | KF nominal (P) | capacidad(P) | KF ajustado (P_eff) |
|---|---|---|---|---|
| 2 | 1.64× | 0.218 | 1.74× | 0.081 |
| 4 | 2.49× | 0.203 | 2.97× | 0.098 |
| 8 | 3.34× | 0.199 | 3.50× | 0.019 |
| 12 | 3.76× | 0.200 | 4.04× | 0.025 |

**Lectura correcta (corrige el informe actual):**

- El `f_s` nominal (~0.20) es un **artefacto** de usar P=12 en una máquina que entrega 4.04×. Toda la ineficiencia de la máquina se cobra como serialización del algoritmo.
- Con el denominador honesto (`P_eff = capacidad`), el `f_s` medido es **0.008 (10M) / 0.025 (50M)**, que **coincide con el declarado (~1 %)**.
- Por lo tanto: **la Ley de Amdahl clásica se cumple** con P efectivo. La narrativa del informe («el término serial crece con P, Amdahl clásica no lo representa») es débil: `par_prefix` es sólo ~3 % de T_par y no puede explicar el 20 %.

## 12. El techo: árbol vs capacidad vs medido

| dataset | T_inf sólo-árbol (s) | speedup sólo-árbol | capacidad | medido P=12 | brecha vs capacidad |
|---|---|---|---|---|---|
| 10M | 1.279 | 3.45× | 4.04× | 3.95× | 2.4 % |
| 50M | 9.669 | 3.46× | 4.04× | 3.76× | 7.1 % |

**Interpretación CRÍTICA — no equivocarse en esto:**

- El «speedup sólo-árbol» (`T_dc / T_inf`, con `T_inf = serial + leaf/n_hojas + Σ t_l/2^l`) asume **fusiones seriales**. Es una **cota INFERIOR** del speedup alcanzable, NO una cota superior: con paralelismo intra-fusión el speedup sube. La medición (3.72–3.95×) lo **supera**, lo que confirma que no es una cota superior.
- La **cota superior real** es la capacidad de la máquina (**4.04×**). La implementación alcanza el **92–98 %** de ella.
- La única brecha defendible: **50M, 8 %** (S=3.72 vs cap 4.04) fuera del IC 95 % → ahí sí hay trabajo no explotado, concentrado en las fusiones grandes (memoria).
- **NO** escribir «cota operativa = min(árbol, capacidad) = 3.4×»: el término de árbol no es una cota superior, y además es de otra sesión. La cota operativa es la capacidad.

## 13. A/B del pinning — `pin_ab.csv`

| modo | mediana (s) | mín | máx | dispersión relativa (máx−mín)/mediana | n |
|---|---|---|---|---|---|
| free | 6.975 | 6.667 | 7.595 | 13.3 % | 7 |
| pinned | 6.884 | 6.741 | 7.876 | 16.5 % | 7 |

**Qué significa:** pinning no reduce la dispersión (pinned ~16 % vs free ~13 %). No se justifica como reductor de varianza; se mantiene fijo por reproducibilidad.

## 14. Validez y límites (declarar en el informe)

1. **Deriva entre sesiones.** Mismo binario (`bwt` del 26-nov) y mismos datos dieron `dc 10M` = 4.06 s (8-dic) y 7.09 s (1-dic): ~1.7×. **Los tiempos absolutos NO son comparables entre sesiones**; los cocientes (speedup, % de fase) sí, porque el slowdown fue ~uniforme.
2. **Seam de sesión.** `amdahl_runs`/`capacity`/`amdahl_prefix` son de 1-dic; `seq_clean`/`seq_prof`/`seq_levels` de 8-dic. La fracción de merge (§3) es de una sesión y el speedup (§6) de otra. El argumento las enlaza → **declarar que se asume invariancia de las fracciones de fase entre sesiones**.
3. **Intercalado térmico (ya corregido).** `run_seq_profile.sh` ahora intercala CLEAN y PROFILE por dataset y rep. Con el orden viejo (todas CLEAN y después todas PROFILE) la fase PROFILE medía con la máquina caliente y parecía 40–60 % más caro; el A/B directo da 2 %. Hoy `seq_prof` y `seq_clean` coinciden (merge 0.955–0.995, nivel-0 −0.5 %).
4. **20M y 30M sin `par`.** Sólo perfil secuencial. No publicar speedup ni «cota operativa» para ellos; marcar como referencia teórica si acaso.
5. **Extrapolación de spans < 5M** en el Modelo 2 (bench sólo 5M y 25M).
6. **WSL2** no expone topología P/E ni frecuencia; los 12 CPUs son equivalentes.
7. **Un solo genoma / prefijo.** Los datasets son prefijos de un ADN real; no hay variedad biológica ni repeticiones genómicas distintas. Declararlo como límite de generalización.

## 15. Índice de artefactos

| archivo | contenido |
|---|---|
| `seq_clean.csv` | 4 datasets × 5 reps: fases secuenciales limpias |
| `seq_prof.csv` | 4 × 3 reps: sub-fases + contadores (`-DPROFILE`) |
| `seq_levels.csv` | 4 × nivel × 3 reps: tiempo y span por nivel |
| `amdahl_runs.csv` | 10M/50M: `dc` y `par` P=1..12 |
| `amdahl_prefix.csv` | 10M/50M: `par_prefix` + detalle |
| `capacity.csv` | capacidad efectiva de la CPU |
| `merge_capacity.csv` | capacidad del kernel de fusión (spans 5M) |
| `bench_merge.csv` | fusión aislada, spans 5M y 25M |
| `pin_ab.csv` | A/B del pinning |
| `fig_amdahl_*.svg` | figuras generadas por el analizador |
| `Scripts/amdahl_analysis.py` | generador del informe |
| `Scripts/test_amdahl_analysis.py` | 33 invariantes de honestidad |

## 16. Qué NO afirmar (errores que corrige este documento)

1. ❌ «La cota por span es 3.4× y se alcanza.» → El speedup **sólo-árbol** es ≈3.4× y es una cota **inferior**; el medido (3.72–3.95×) la supera. El techo es 4.04×.
2. ❌ «El `f_s` medido es 20 %, Amdahl clásica falla.» → El 20 % es P nominal. Con P efectivo (4.04×) es 0.8–2.5 %, que coincide con el declarado (~1 %). Amdahl se cumple.
3. ❌ «La cota operativa = min(span, capacidad).» → El término de árbol no es cota superior. La cota operativa es la capacidad, y además es de la misma sesión que el speedup.
4. ❌ «20M/30M alcanzan X×.» → No hay medición `par` para ellos.
5. ❌ «El kernel de fusión sólo escala 2.3×, así que todo el merge está limitado a 2.3×.» → Esa cifra es de fusiones grandes (5M); el grueso del trabajo son niveles chicos en caché.

## 17. Siguiente paso sugerido

1. Congelar esta tabla de cifras canónicas (§2) como la referencia del cuerpo del informe.
2. Escribir con la estructura: problema → marco (BWT, DC, Amdahl, Karp-Flatt, span, capacidad) → metodología → resultados (perfil, speedup, Amdahl honesto, techo, kernel) → discusión (techo = memoria) → conclusiones (+ medir niveles <5M, más genomas, SIMD).
3. Cada cifra citada con su artefacto (§15) y cada límite con su aviso (§14).

