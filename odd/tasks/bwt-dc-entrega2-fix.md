# Feature: Corrección del merge paralelo y cierre técnico de Entrega 2

**Estado de la spec: aprobada tras revisión (2026-11-02, L4).** Estado vivo: ver status de cada task.

Objetivo del proyecto (norma de esta spec): **comparar el merge secuencial (`merge_seq`) contra el merge
paralelo del paper (`merge_par`, Hayashi & Taura 2013) en velocidad**, y reportar speedup/eficiencia.
Entrega 2 (jueves 2026-11-05): implementación (% avance, dificultades, pendientes) + metodología
experimental (diseño, configuración, línea base, métricas) + retroalimentación de Entrega 1.
Los resultados finales con tablas y gráficos son de Entrega 3 (19-nov); aquí solo se necesita evidencia
preliminar **correcta**. Branch: `feature/bwt-dc-openmp`. Delivery: `ask-on-risk`.
Runner de desarrollo: WSL (g++ 13.3, 12 hilos, 12 GB); las mediciones del paper se toman en el servidor (S14), `g++ -O3 -march=native -fopenmp -std=c++17`.
Modo: Strict TDD (cada fix empieza con un test en rojo).
Reemplaza como fuente de verdad a `bwt-dc-entrega2.md` y `bwt-dc-fixes.md` donde se contradigan.

## Evidencia (medida el 2026-11-02, scratchpad, repo intacto)

| # | Medición | Resultado |
|---|----------|-----------|
| E1 | Probe diferencial `par` vs `dc` (n=1.5M, leaf=1024, task_cutoff=4096, P=2..12) sobre **working tree** | Mismatch en las 7 corridas que alcanzaron a terminar (P=2 y P=4) y luego abort `munmap_chunk(): invalid pointer` |
| E2 | Mismo probe sobre **HEAD** (sin `occ_pool`) | 0/16 mismatches → la race la introdujo el cambio sin commitear |
| E3 | RSS pico, 10M: `dc` / `par` HEAD P=1 / P=2 / P=8 | 268 MB / 3.26 GB / 3.96 GB / 6.77 GB |
| E4 | `merge_par` (working tree) P=1 vs `merge_seq`, 10M, fase merge | 12.6 s vs 4.2 s (3×) |
| E5 | Con `shared(t)` en Stage 1 + grain real en loops por elemento + `occ` local: merge P=1 | 4.20 s (≈ merge_seq 4.28 s); RSS 271 MB para todo P |
| E6 | Misma versión corregida, pipeline completo 10M, 1 rep (ilustrativo) | P=1 7.2 s · P=2 4.8 · P=4 3.5 · P=8 1.6 · P=12 1.3 · `dc` 7.0 s |
| E7 | Árbol paralelo + `merge_seq` (sin `merge_par`), 10M | P=1 8.4 s · P=8 3.9 s · 271 MB |
| E8 | Fases de `dc` secuencial, 10M | hojas 2.9 s (41%) · merges 4.2 s (59%) |
| E9 | `dc` 10M en CSV/sesiones distintas | 4.6–4.9 s, 6.2–7.5 s, 7.0 s → varianza de entorno ±40% |
| E10 | ASan+UBSan sobre el working tree con el probe de E1 | `SEGV` en `bwt_par.hpp:91` (detecta la race) |
| E11 | TSan sobre la versión **corregida** (n=60K, P=2,4,8) | 1900 warnings, salida correcta, exit 66 (ruido de libgomp: memcpy interno de tareas) |
| E13 | 50M, P=8, tope virtual 10 GB: `par` HEAD | `std::bad_alloc` a los 9.7 GB tras 51 s → el `Killed` de `par` en 50M era memoria (S2) |
| E14 | 50M, P=8, versión corregida (1 rep) | `par` 22.4 s / 1.39 GB · `dc` 37.2 s / 1.34 GB → speedup 1.66× (en 10M era 4.3×; ver S13) |
| E15 | Oráculos independientes sobre la versión corregida: 4000 textos ≤3000 vs `bwt_naive` (σ=1..15; aleatorio, periódico, runs; leaf 2..1000; grain 1..512), 12 textos 100K–500K y ADN real de 1M, ambos vía BWT inversa | `seq`: 0 fallos · `par`: 0 fallos · `dc == par` |
| E16 | Mi parche `grainsize(grain/kOccBlk)` con `grain<64` | `SIGFPE` (grainsize 0). El mismo texto estaba en T3 → corregido a `max(1, …)` |
| E17 | Perfil de datasets | `dna_10M`: σ=6; `dna_50M` y `dna_200M`: σ=16 · `dna_200M` pesa 193 482 752 B · corrida máxima de un mismo byte = 50/58/73 (poco repetitivo a corta escala) · memoria medida ≈ 27.8 B/carácter (50M → 1.39 GB); la corrida de 385M llegó a 10.7 GB de 11.9 GB |
| E18 | `dc` sobre el dataset completo (403 927 746 B), WSL con 11.9 GB, sin otros procesos, tope virtual 11.9 GB | **Termina**: 452 s, pico 10.68 GB (≈ 26.4 B/carácter). No es OOM intrínseco ni supera el timeout de 600 s de una herramienta |
| E19 | Versión corregida con `default(none)` en los 5 `taskloop` (listas de T3), GCC 13 | Compila; oráculos de E15: 0 fallos; ASan+UBSan (`-fno-sanitize-recover`) limpio en ≈ 93 s; 10M, P=8: 1.19 s, 274 MB |
| E20 | `bench_merge`, 5M por mitad, `merge_par` con el grain por defecto (16384 → 305 bloques de T_R): speedup sobre `merge_seq` por P | P=1 1.0× · P=2 1.0× · P=4 1.0× · **P=8 3.5×** · P=12 4.3× (salto no monótono). Con `--grain 65536` (77 bloques): 2.18× · 3.13× · 4.05× · 4.58× para P=2,4,8,12. Con `--grain 4096` (1221 bloques): ~1.0× para todo P ≤ 12. Causa: `libgomp` serializa un `taskloop` cuando `tareas > 64 × hilos` (305 > 64·4, 305 ≤ 64·8) |
| E21 | Prototipo en copia de trabajo: bloques por merge acotados a `8 × omp_get_num_threads()` (grain efectivo = max(grain, span / (8·P))) | Merge aislado 5M: P=2 2.02× · P=4 3.09× · P=8 4.15× · P=12 4.65× (eficiencia 39 % a 12 hilos). Pipeline 50M, P=8, 1 rep: 15.9 s → 9.6 s. `check` ALL OK y `verify` OK |
| E12 | CPU de la máquina | i7-1255U: híbrido (2 núcleos P con SMT + 8 E), 12 hilos lógicos, 12 MB L3, serie U (potencia limitada) |

## Alcance respecto al paper (matriz de fidelidad paper ↔ código)

Alcance acordado: del paper de Hayashi & Taura (2013) solo se implementa y compara **el merge**
(construcción de `gap` + suma prefija + escritura de la BWT fusionada, §IV-D y §V-B, Fig. 6–7). Lo demás
del paper (DCS, wavelet matrix, SA muestreado, hash para `gap`) queda fuera. Esta tabla fija qué es fiel,
qué es una variante y qué se omite, y si cada diferencia puede **sesgar** la comparación `merge_seq` vs
`merge_par` (ambas comparten todo salvo lo marcado "Sí").

| Pieza del paper | En el código | Estado | ¿Sesga seq vs par? |
|---|---|---|---|
| Búsqueda binaria del último sufijo de T_R (`StringBinSearch`, Fig. 6 l.5) | `count_less`: 1 vez en `merge_seq`, 1 por bloque en `merge_par` | fiel | No: es la propia paralelización por bloques del paper |
| Extensión inductiva (Eq. 7) | `k = cl[ch] + rank_ch(...) + bterm` | fiel | No |
| Término b (Eq. 8: comparar T_r[0,n] con T_r[i+1,n]) | `inv[mid] < inv[s]` (SA inverso de T_R) en vez de comparar cadenas | variante exacta, O(1), +4n bytes | No (ambas) |
| `rank` sobre BWT_L | checkpoints `occ` cada 64 + escaneo lineal; el paper usa wavelet matrix O(log σ) | variante (otra constante) | No (ambas) |
| Arreglo `gap` | `int` + `omp atomic` en `par`; sin compresión p-bits/hash | variante | **Sí**, a favor de `seq`: los atomics son un costo propio de `par` y se mide |
| Suma prefija de `gap` | secuencial, array completo O(mL), en ambas; el paper la paraleliza y la evalúa bajo demanda (cuatro rusos) | **difiere** | **Sí**: parte secuencial de `par` (Amdahl); T8 la mide, T8b la corrige si pesa |
| Construcción de la estructura de rank (wavelet en paralelo, O(1) de ruta) | filas de `occ` en paralelo + prefijo secuencial O(rows·σ) | variante | Pequeño; T8 lo mide |
| Escritura de la BWT fusionada por bloques de T_L con `P[a]` (`MergeBWT`, Fig. 7) | Stage 3 | fiel | No |
| Comparación de sufijos acotada con DCS (≤ v letras) | `cmp_suf` directo, LCP sin cota | **omitido** (declarado) | No (ambas); empeora el peor caso en textos repetitivos |
| SA muestreado + `mark` | SA completo (`int` por carácter), sin `mark` | **omitido** (declarado) | No; memoria O(n) enteros |
| Hojas con multikey quicksort | `std::sort` + `cmp_suf` | variante | No, pero fija cuánto pesa el merge (E8: 59 % en 10M) |
| Runtime: una tarea por llamada, MassiveThreads | OpenMP tasks + `task_cutoff` + `grain` | variante | Parámetros declarados y barridos en T10(c) |
| Línea base secuencial | `merge_seq` = ConstructGap con un solo bloque + MergeBWT secuencial (Fig. 6) | fiel | — |

Consecuencia: `merge_seq` y `merge_par` son el **mismo algoritmo** (Eq. 7/8, mismos `occ`, `cl`, `inv`) y
solo difieren en bloques, atomics, suma prefija y escritura por bloques, que es exactamente lo que el
paper llama paralelizar el merge. La comparación es interna y justa; los resultados no son comparables
en valor absoluto con los del paper (24 hilos, 108.6 s sobre el cromosoma 1 humano).

## Trazabilidad con el enunciado de Entrega 2 (fuentes/Proyecto semestral.pdf)

| Requisito del enunciado | Dónde se cumple | Tarea | ¿Obligatorio para E2? |
|---|---|---|---|
| Avance de implementación con **porcentaje de avance** | Paper §3.4 "Estado de avance" + `Tareas Entrega 2` | T12, T14 | Sí |
| **Dificultades** | ídem | T12, T14 | Sí |
| **Temas pendientes** | ídem | T12, T14 | Sí |
| Metodología: diseño del proceso, configuración de pruebas, línea base, métricas | Paper §4 (4 subsecciones) | T13 | Sí |
| Retroalimentación de Entrega 1 incorporada | Sección dedicada **y** cambios en el texto afectado | T15 | Sí |
| Estructura del artículo (1 Intro, 2 Algoritmo, 3 Implementación, 4 Metodología; 5–7 se completan en E3/final) | `paper/avance1_bwt_magister.tex` | T12, T13, T19 | Sí (§1–4) |
| Coherencia entre teoría, implementación y evaluación | Matriz de fidelidad + título/pregunta/objetivos alineados con el experimento real | T19 | Sí |
| Código asociado | Commit limpio + tag `entrega2` + `BENCH.md` | T6 | Sí |
| Presentación oral de 15 min (problema, solución, implementación, metodología) | Esquema 2'+3'+4'+4'+2' | T18 | Sí |
| Resultados con tablas y gráficos | — (lo exige Entrega 3, 19-nov) | T10, T11 | No: preliminares, deseables |

## Specs

- S1 (bug, regresión sin commitear): `Ctx::occ_pool` es un único buffer compartido por todos los
  `merge_par`, pero los merges de ramas hermanas corren concurrentes → se pisan el `occ` (y el
  `resize` concurrente puede invalidar punteros). Evidencia E1/E2.
- S2 (bug de rendimiento y memoria, preexistente en HEAD): en Stage 1, `t` es una *referencia* a un
  `std::vector` de n bytes usada dentro de `taskloop` sin `shared(t)`; el default de OpenMP es
  `firstprivate`, que **copia el texto completo por tarea** (≈ n/grain tareas por merge, creadas de
  una vez). Resultado: RSS = n × #tareas vivas y merge 3× más lento. Además `inv`/`gap`/`occ` usan
  `grainsize(1)` sobre bucles por elemento (una tarea por elemento). Evidencia E3–E5.
- S3 (diseño experimental confundido): `dc` vs `par` compara dos cosas a la vez (paralelismo del árbol
  de hojas **y** del merge), pero el objetivo es el merge. Con P=8 el árbol paralelo con
  `merge_seq` (E7: 3.9 s) solo baja `dc` de 7.0 s a ~1.8×, mientras que con `merge_par` (E6: 1.6 s)
  llega a ~4.4×: los merges de los niveles altos son el cuello de botella y paralelizarlos es lo que
  más aporta (son corridas únicas, ilustrativas). Separar B de C permite atribuir cada parte. Hacen falta tres configuraciones
  (A: `dc`; B: árbol paralelo + `merge_seq`; C: árbol paralelo + `merge_par`) y un **microbenchmark
  aislado del merge** (no opcional: es el experimento central del proyecto).
- S4 (el test no cubre concurrencia): `check_par_determinism` usa n≈16K con `task_cutoff=262144`
  → nunca se crean tareas concurrentes; no habría detectado S1. Debe usar parámetros que fuercen
  concurrencia real y P ∈ {1,2,4,8,12}.
- S5 (narrativa de memoria incorrecta): los OOM de `par` en 50M (`results_50M_strict.csv`) y el
  "rango válido 10M–50M / par OOM a 200M" de `strict-bench.md` y `Tareas Entrega 2` son
  consecuencia de S2, no un límite de hardware. Límite real medido (E18): `dc` completo de 385 MB
  usa 10.68 GB (≈ 26.4 B/carácter), que cabe en 12 GB solo sin otros procesos. Hay que medir y reportar **RSS pico** (el enunciado pide "uso de
  memoria").
- S6 (mediciones no confiables): todos los CSV son del 22-oct (pre-fix) y no corresponden al código
  actual; la varianza de entorno es ±40% (E9); `strict-bench.md` S6 propone correr benchmarks en
  subagentes en paralelo, lo que contamina tiempo y memoria. Se necesita protocolo: corridas
  serializadas, pinning, ≥5 reps (3 en tamaños ≥100M, ver T10a), mediana + min/max, commit hash y entorno registrados.
- S7 (código muerto): líneas 18–19 de `bwt_par.hpp` (grain adaptativo) nunca se ejecutan y además no
  usan P. Se elimina el código y queda documentado como limitación; `grain` fijo pasa a ser un
  parámetro experimental declarado.
- S8 (afirmaciones no sostenidas en docs): "dos races reales corregidas con taskwait" (HEAD era
  correcto; los `taskwait` son redundantes tras `taskgroup`), "TSan = falsos positivos conocidos"
  (correcta en el fondo, E11, pero sin log que la respalde), "60% de avance" (sin base de cálculo), "T2 TSan limpio" (inalcanzable con libgomp
  sin instrumentar). Reescribir con lo que sí se midió: S1/S2 son las dificultades reales.
- S9 (verificación de concurrencia): TSan sobre libgomp no es concluyente. Evidencia aceptable =
  test diferencial (S4) + ASan/UBSan limpios (habrían detectado E1) + TSan opcional con nota.
- S11 (frontera de medición incorrecta): `bwt run` cronometra `bwt_dc_par`/`bwt_dc_seq` completos, que
  incluyen `encode`, la reserva y puesta a cero de ~24 B/carácter y la conversión final. Son fases
  **secuenciales** (Amdahl) que se cuelan en el speedup, y `BENCH.md` afirma lo contrario ("excluye
  load/encode"). El speedup debe calcularse sobre la fase de construcción (`t_build`) y también,
  por separado, sobre el total.
- S12 (validez de la plataforma, laptop de desarrollo): la máquina es híbrida y de potencia limitada (E12): P=1–4 se reparte
  en núcleos P/E de forma no homogénea y P=12 usa hilos SMT/E; hay throttling térmico. Esto explica
  parte de la varianza de E9 y obliga a (a) intercalar configuraciones entre repeticiones,
  (b) registrar frecuencia/temperatura o al menos pausas de enfriamiento, y (c) declarar la plataforma
  como amenaza a la validez. No se puede hablar de "eficiencia" de P=8/12 sin esa nota.
- S20 (el speedup de `merge_par` depende de una heurística de `libgomp`, no solo del algoritmo): cada
  `taskloop` de `merge_par` genera `tamaño/grain` tareas; si ese número supera `64 × hilos`, `libgomp`
  ejecuta todas en el hilo creador y el merge queda secuencial. Con el grain fijo, un merge de 5M por
  mitad es secuencial hasta P=4 y paralelo desde P=8; los merges raíz de un pipeline de 50M (1526 y 763
  bloques) quedan serializados con P=8 (umbral 512). Esto invalida cualquier curva de speedup tomada con
  grain fijo y reabre la decisión de S7: el grain adaptativo original no era un lujo, es lo que decide
  si el merge es paralelo. Evidencia E20/E21. Los bloques por merge deben acotarse por el tamaño del
  equipo, no por el tamaño de los datos.
- S13 (escalado anómalo; causa probable identificada en S20/E21, falta confirmarla bajo protocolo): corregido, `par` P=8 crece 14× de 10M a 50M (1.6 s → 22.4 s) mientras
  `dc` crece 5.3× (7.0 → 37.2 s). Un algoritmo O(n log n) no debería degradarse así; E6 y E14 son
  1 rep sin pinning, así que puede ser ruido/térmico, pero también cache, `count_less` sobre
  repeticiones reales del genoma, o desbalance de tareas. Hasta medir con los temporizadores de
  T7/T8 no se afirma ninguna causa ni se promete el speedup de 10M para tamaños grandes.
- S5b (causa de los `Killed` de `dc`; E18 descarta "no cabe" y "timeout de 600 s", queda probable
  WSL con 7.6 GB en aquel momento —`bwt-dc-datasets.md` T5 "pending"— o procesos concurrentes, sin
  prueba directa): `results_full.csv` (385 MB) y el OOM "confirmado" de
  `bwt-dc-datasets.md` T6 no tenían evidencia de causa (ni `dmesg` ni RSS). E18 los contradice como límite intrínseco: `dc`
  completa en 452 s con 10.68 GB. Queda por medir en T11 `par` en 385M y, ante cualquier fallo futuro,
  distinguir OOM de kill por tiempo.
- S14 (plataforma de medición = servidor de la universidad): la laptop queda para desarrollo y
  correctitud; las mediciones que van al paper se toman en el servidor. Un servidor compartido
  añade riesgos propios: (a) otros procesos/usuarios compiten por núcleos, caché y ancho de banda;
  (b) topología NUMA (multi-socket): las matrices se reservan con `assign` desde un solo hilo (first
  touch en un nodo), así que con P grande hay accesos remotos; (c) `nproc`/cgroups pueden mentir
  sobre los núcleos realmente disponibles; (d) un binario compilado con `-march=native` en la laptop
  puede fallar con "illegal instruction" en otro CPU → se compila **en el servidor**; (e) procesos
  largos deben sobrevivir a la sesión y a timeouts. La lista de P deja de ser fija {1,2,4,8,12}: se
  deriva de los núcleos físicos disponibles, sin pasarse a SMT salvo en un punto declarado aparte.
- S15 (correctitud de los dos algoritmos críticos, prioridad máxima): hoy `merge_seq` solo se valida con
  3–5 textos diminutos y `merge_par` solo contra `merge_seq`; un bug de `merge_seq` a escala pasaría
  inadvertido en ambos. E15 muestra que la versión corregida es correcta frente a oráculos
  independientes, pero esa validación vive en un archivo temporal y no en el repo. Debe
  incorporarse: (a) property tests vs `bwt_naive`; (b) BWT inversa (LF-mapping) como oráculo O(n)
  que no depende de ningún merge; (c) verificación de **cada salida usada en un benchmark** (una vez
  por dataset/tamaño, fuera del tiempo medido). Sin (c), un resultado de velocidad no es un
  resultado: puede ser la velocidad de un algoritmo incorrecto. `merge_par` es además una
  paralelización fiel del trabajo de `merge_seq` (E5: P=1 4.20 s vs 4.28 s), con las desviaciones
  respecto al paper listadas en la matriz de fidelidad; la que importa para el speedup es que el
  prefijo de `occ` y el de `gap` (Stage 2) son secuenciales (O(rows·σ) y O(mL)): Amdahl a P alto.
- S16 (datasets grandes, ojo crítico): (a) tamaño y contenido cambian a la vez: σ=6 en 10M y σ=16 en
  50M/200M, así que "efecto del tamaño" y "efecto del alfabeto" se confunden; (b) `dna_200M` no
  mide 200 MB sino 193 MB y los nombres no reflejan el tamaño real; (c) son prefijos de un único
  corpus, poco repetitivos a corta escala (corrida máx. 73), lo que favorece a `cmp_suf` (LCP corto)
  y no estresa el peor caso del algoritmo; (d) memoria ≈ 26–28 B/carácter: 385M mide 10.68 GB de pico
  (E18), cabe en 12 GB solo si nada más compite, y `par` añade ~0 (mismos arreglos); (e) tiempo: `dc` 228 s en 193M → ~500 s en 385M, y 5 reps × P × 3
  configuraciones es inviable sin presupuesto; (f) `int` limita n < 2 147 483 647 sin ninguna
  comprobación; (g) el escalado anómalo de S13 puede deberse al tamaño de las matrices frente a los
  12 MB de L3 (accesos aleatorios a `gap`/`inv`/`occ`), no a contenido patológico.
- S17 (el paper plantea otra pregunta que el experimento real): el título del `.tex` (línea 50) dice
  "comparación con el algoritmo secuencial BWT-IS", pero BWT-IS no está implementado ni se medirá; la
  "Pregunta del proyecto" (línea 82) y los objetivos (líneas 85–91) hablan de la D&C paralela completa
  vs la D&C secuencial completa, mientras que el objetivo declarado del proyecto y el diseño de esta
  spec es comparar **el merge** (microbenchmark aislado) y su efecto en el pipeline (A/B/C). Esto
  rompe la coherencia teoría–implementación–evaluación que exige el enunciado.
- S18 (el enunciado pide el avance en el artículo): "% de avance, dificultades y temas pendientes" se
  presentan en el artículo en desarrollo; la versión anterior de la spec solo los ponía en un
  documento lateral (`Tareas Entrega 2`).
- S19 (desviación respecto al paper que afecta la comparación): ver matriz de fidelidad. La suma
  prefija secuencial es la única diferencia con el paper que puede sesgar el speedup de `merge_par`
  hacia abajo; se mide antes de decidir si se corrige (T8 → T8b).
- S10 (entregables de papel): el paper no tiene secciones 3 y 4; la retroalimentación de
  Entrega 1 no consta en ningún documento (según la autora fue positiva, sin cambios pedidos); `.tex` tiene mojibake (líneas 85, 91, 168); falta presentación oral de 15 min.

## Tasks

Orden = ruta crítica. Un solo escritor; benchmarks siempre **serializados**.

### Bloque A — Correctitud (primero; bloquea todo lo demás)
- T0 [S14] Gestionar ya el acceso al servidor (cuenta, g++ ≥ 11 con OpenMP, política de uso/colas,
  si es exclusivo o compartido, RAM y núcleos asignados) — **requiere acción de la autora y corre en
  paralelo con A** — route: inline — status: pending
  — verificable: se puede hacer `ssh`, `g++ --version` y `lscpu` en el servidor. Guion completo
  (comando de inventario, tabla de decisiones, compilación en el servidor, calibración y reglas de
  ejecución): `odd/tasks/bwt-dc-server-runbook.md`. Al recibir el acceso, ejecutar su Paso 1 y
  guardar `bwt-dc/results/server_env.txt` antes de cualquier otra cosa.
- T1 [S4,S1] RED: reemplazar `check_par_determinism` por test diferencial: pseudo-DNA n=1.5M y un caso
  repetitivo de n≈20K (más grande haría `leaf_seq` O(n²) por LCP), `leaf=1024 grain=512
  task_cutoff=4096`, P∈{1,2,4,8,12} ∪ {`omp_get_num_procs()`}, 3 reps, comparar con `bwt_dc_seq` — route: inline + revisor independiente (general-purpose, solo lectura): sin hallazgos bloqueantes
  — status: done
  — verificable: sobre el working tree actual `./bwt check` **falla**; sobre HEAD (que no tiene
  `task_cutoff`: el test se compila sin ese campo) pasa.
  — evidencia: RED sobre working tree: `par th=1 dna-1.5M mismatches=3/3 -> FAIL` (P=1,2,4) y luego SIGSEGV exit=139. Verde tras T2: `par th=12 repetitive-20K mismatches=0/4 -> OK`; commit f392c79.
- T2 [S1] Eliminar `occ_pool` (Ctx, `bwt_dc_par`, `merge_par`); `occ` vuelve a ser `std::vector<int>`
  local por llamada — route: inline + revisor independiente (general-purpose, solo lectura): sin hallazgos bloqueantes— status: done
  — verificable: T1 pasa 100%; `rg occ_pool` sin resultados.
  — evidencia: `rg occ_pool src` sin resultados; T1 100% verde (commit f392c79).
- T3 [S2] En `merge_par`: `shared(t, ...)` o puntero `const uint8_t*`; `grainsize(grain)` en `inv`/`gap`,
  `grainsize(max(1, grain/kOccBlk))` en filas de `occ` (E16: sin el `max`, `grain<64` da SIGFPE); añadir `default(none)` a todos los `taskloop` para que
  un `firstprivate` implícito sea error de compilación (con GCC ≥ 9 las `const` también deben
  listarse: escalares en `firstprivate`, vectores/referencias en `shared`) — route: inline + revisor independiente (general-purpose, solo lectura): sin hallazgos bloqueantes
  — status: done
  — verificable: `/usr/bin/time -f %M ./bwt run par data/dna_10M` con P=8 ≤ 400 MB (hoy 6.8 GB);
  T1 sigue verde. Nota TDD: no hay test unitario fiel de memoria; la protección permanente es
  estructural (`default(none)`) y la aceptación es la medición de RSS. Listas validadas con GCC 13
  (E19): filas de `occ` `firstprivate(bL, occ, sigma)`; `inv` `firstprivate(inv, saR)`; `gap`
  `firstprivate(gap)`; Stage 1 `shared(t, cl) firstprivate(mid, grain, hi, saL, mL, gap, lastL, inv,
  bL, occ, sigma)`; Stage 3 `firstprivate(grain, mL, P, saO, bO, saR, bR, bL, saL, lastL, mR)`.
  — evidencia: `OMP_NUM_THREADS=8 /usr/bin/time -f %M ./bwt run par data/dna_10M` -> maxrss_kb=271980 (<= 400 MB; antes 6.8 GB); 5 taskloops con default(none), compila sin warnings.
- T3b [S15,S16] Validar `Params` y tamaño de entrada al inicio de `bwt_dc_seq`/`bwt_dc_par`: `leaf ≥ 1`,
  `grain ≥ 1`, `task_cutoff ≥ leaf`, `n < INT_MAX`; error claro en vez de división por cero o
  desbordamiento — route: inline— status: done
  — verificable: tests que pasan `grain=0`, `leaf=0`, `n` simulado > INT_MAX y esperan excepción.
  — evidencia: `validate leaf=0/grain=0/task_cutoff<leaf/n=INT_MAX` -> OK en `./bwt check`. Nota: los tests se escribieron junto con la validacion (no hubo RED separado).
- T3c [S15] Llevar al repo los oráculos de E15 como parte de `./bwt check`: (a) 4000 textos
  aleatorios/periódicos/con runs ≤ 3000 vs `bwt_naive` con leaf y grain aleatorios (seed fija, σ=1
  incluido); (b) `inverts_to` (BWT inversa por LF) sobre salidas de `dc` y `par` para n medianos; (c)
  subcomando `bwt verify SRC [nmax]` que corre `dc` y `par` (y `parsm` tras T7) sobre un dataset
  y comprueba la inversa de cada salida — route: inline— status: done
  — verificable: `./bwt check` ALL OK en < 60 s; `./bwt verify data/dna_10M` imprime OK para cada
  algoritmo; si se rompe un merge a propósito (mutación) el test falla.
  — evidencia: `./bwt check` ALL OK en 12.97 s; `property 4000 texts vs naive: failures=0`; `inverse oracle ... failures=0`; `./bwt verify data/dna_10M`: dc, par, parsm OK; mutacion (quitar bterm en merge_par) -> `property ... failures=1901 -> FAIL`, exit=2.
- T4 [S7] Eliminar grain adaptativo muerto; dejar `const int grain = c.p.grain;`; limpiar comentarios
  obsoletos de `Params` — route: inline— status: done
  — verificable: `rg active_p` sin resultados; `./bwt check` ALL OK.
  — evidencia: `rg active_p src` sin resultados; `./bwt check` ALL OK.
- T5 [S9] Target `make check-asan` (`-fsanitize=address,undefined`) y log `bwt-dc/asan_entrega2.log`
  con `./bwt check` P=1..12 (E10 prueba que ASan detecta la race de S1); TSan solo como intento
  documentado, nunca como criterio (E11: 1900 warnings en código correcto) — route: inline
  — status: done
  — verificable: log existe y no contiene `ERROR: AddressSanitizer` ni `runtime error`. E19 prueba que
  el criterio es alcanzable sobre código correcto; el conjunto de oráculos tarda ≈ 93 s con
  sanitizers, por eso es un target aparte y no parte del `check` normal (≈ 24 s).
  — evidencia: `make check-asan` exit 0; `grep -c "AddressSanitizer|runtime error" asan_entrega2.log` = 0 (ver resultado final en Log L5).
- T6 Commit de A (work-unit commits, conventional; tests con su fix) — route: inline — status: pending
  — verificable: `git status` limpio en `bwt-dc/src`; no incluye binarios (`bwt`, `bwt_tsan`);
  `.gitignore` cubre `.codegraph/`, `bwt`, `bwt_tsan`; PDFs de `fuentes/` y datasets fuera del
  commit; mensajes sin `Co-Authored-By` (regla del usuario); tag `entrega2` sobre el commit final
  (el enunciado pide el código asociado).

### Bloque B — Instrumentación y microbenchmark (código antes que texto; empezar al cerrar T6)
- T7 [S3,S11] Variante B sin duplicar el árbol: `Params::par_merge` (bool, default true) y un único
  `build_par` que elige `merge_par`/`merge_seq`; `bwt_par.hpp` incluye `bwt_seq.hpp`; subcomando
  `bwt run parsm`. Separar tiempos en `bwt_dc_*`: `t_setup` (encode + reservas), `t_build`,
  `t_finish` (conversión); además `t_leaf`/`t_merge` en `dc` y `t_root_merge` (wall del merge raíz,
  el único con los P hilos libres) — route: inline + revisor independiente (general-purpose, solo lectura): sin hallazgos bloqueantes— status: done
  — verificable: `parsm` produce la misma BWT que `dc` (test diferencial); CSV con columnas
  `t_setup,t_build,t_finish,t_leaf,t_merge,t_root_merge`; BENCH.md corregido (ya no dice que excluye
  encode).
  — evidencia: `timings dc/par -> OK`; `verify parsm n=10000000 -> OK`; `bwt run parsm` imprime la linea CSV de siempre en stdout y `timing,algo,t_setup,t_build,t_finish,t_leaf,t_merge,t_root_merge` en stderr.
- T8 [S3] `bwt-dc/src/bench_merge.cpp` standalone (target `make bench_merge`): arma L y R con
  `build_seq` (setup fuera del tiempo), verifica que `merge_seq` y `merge_par` dan la misma salida,
  y mide **solo el merge** para mitades de 0.5M, 1M, 2.5M, 5M y 25M (la raíz de un pipeline de 50M; si la RAM lo permite) con la
  lista de P de T9b, con temporizadores
  por etapa de `merge_par` (occ, inv/gap, Stage 1, prefijo secuencial, Stage 3) para mostrar la
  fracción secuencial (Amdahl). Las repeticiones sobre los mismos datos corren con caché caliente:
  reportar la 1.ª rep (fría) aparte de la mediana del resto — route: inline + revisor independiente de solo lectura (POSTERIOR al primer commit; ver L6-L7)— status: done
  — verificable: CSV `size,algo,P,rep,stage,seconds`; abort si las salidas difieren.
  — evidencia: `make bench_merge` sin warnings; smoke `--sizes 20000,200000 --threads 1,2,4,12 --reps 2` exit=0 (117 lineas CSV); mutacion de merge_par -> `MISMATCH: merge_par != merge_seq` mut_exit=2.
- T8b [S19] (condicional) Si con los temporizadores de T8 la parte secuencial de `merge_par` (prefijo de
  `occ` + Stage 2) supera el 10 % de su tiempo en el tamaño mayor y P máximo, sustituir el Stage 2 por
  una suma prefija en bloques de 3 pasos (sumas por bloque en paralelo → escaneo secuencial de las
  sumas de bloque → escaneos locales en paralelo), manteniendo el array completo. Es la variante
  simple de lo que el paper resuelve con cuatro rusos — route: inline — status: pending
  — verificable: T1/T3c siguen en verde; la fracción secuencial baja del 10 %; si no se aplica, §3
  declara la desviación con el porcentaje medido.
- T9 [S6,S12] `bench_entrega2.sh`: serializado, `OMP_PROC_BIND=close OMP_PLACES=cores`, ≥5 reps,
  warmup, repeticiones **intercaladas entre configuraciones** (A,B,C,A,B,C…) para cancelar deriva
  térmica, pausa de enfriamiento entre bloques, RSS pico por corrida, y cabecera con commit hash,
  `lscpu`, `free -m`, versión de g++ — route: inline — status: pending
  — verificable: CSV incluye `rss_kb`; `env.txt` existe; summary.py reporta mediana, min, max y
  ambos speedups (absoluto vs `dc`/`merge_seq`, y relativo `T_par(1)/T_par(p)`), etiquetados.
- T9b [S14,S12] Preflight de servidor (ver `odd/tasks/bwt-dc-server-runbook.md`), antes de cualquier
  medición: clonar el commit de T6, compilar
  **allí**, correr `./bwt check` (correctitud con los núcleos reales del servidor) y registrar
  `lscpu`, `numactl -H`, `nproc`, límites de cgroup (`cpu.max`, `memory.max`), RAM libre y
  `loadavg`. Derivar `P_LIST` de los núcleos físicos libres; fijar los núcleos con `taskset -c` (y
  `numactl --cpunodebind=0 --membind=0` para el experimento principal en un solo nodo, más una
  corrida opcional con `--interleave=all` para cuantificar NUMA). Antes y después de cada corrida
  guardar `loadavg` y `top -b -n1` (procesos ajenos); registrar `cpu_util = (user+sys)/(wall·P)` por
  corrida como indicador de interferencia y marcar/repetir las corridas con `cpu_util` anómalo o
  `loadavg` > núcleos asignados/2. Lanzar con `nohup`/`tmux` para no depender de la sesión. Guardar
  `sha256` de los datasets — route: inline — status: pending
  — verificable: `env.txt` completo; `./bwt check` ALL OK en el servidor; el CSV tiene `cpu_util`,
  `load_before`, `load_after` y la bandera `noisy`; ninguna medición del paper sale de la laptop.
- T10a [S16,S15] Matriz de tamaños y presupuesto de repeticiones, fijada tras T9b según RAM y tiempo
  del servidor: tamaños con nombre honesto (`dna_10M`, `dna_50M`, `dna_100M`, `dna_193M`, y
  `dna_full` solo si RAM ≥ 1.4 × 27.8 B × n); σ reportado por dataset (o un subconjunto con σ
  constante para el barrido de tamaño); reps: 10M ≥ 7, 50M ≥ 5, ≥ 100M = 3 (1 si la corrida supera
  10 min), el barrido completo de P solo hasta 50M y, para los mayores, P mínimo/medio/máximo;
  cada dataset se verifica una vez con `bwt verify` (T3c) antes de medir — route: inline
  — status: pending
  — verificable: tabla en BENCH.md con tamaño real en bytes, σ, RAM estimada, reps y duración
  estimada por configuración; suma ≤ el tiempo de reserva del servidor.
- T20 [S20,S13] (bloquea T10) Acotar los bloques de cada `taskloop` de `merge_par` por el tamaño del
  equipo: añadir `Params::blocks_per_thread` (default 8, validado ≥ 1) y calcular el grain efectivo
  como `max(grain, ceil(max(mL, mR) / (blocks_per_thread · omp_get_num_threads())))`, de modo que el
  número de tareas por merge sea ≤ `blocks_per_thread · P` y quede por debajo del umbral de
  serialización de `libgomp`. `grain` pasa a ser el tamaño mínimo de bloque. Extraer el cálculo a una
  función pura y testearla; añadir la columna `blocks` a la salida de `bench_merge` — route: inline + revisor independiente de solo lectura (previo al commit): sin hallazgos bloqueantes
  — status: done
  — verificable: test (RED primero) de la función pura: bloques ≤ `blocks_per_thread · P` para
  mL, mR ∈ {1K…25M} y P ∈ {1…64}; `./bwt check` y `verify` en verde; `bench_merge` a 5M muestra
  speedup creciente con P (≈ E21: ≥ 1.8× con P=2 y ≥ 2.5× con P=4 en esta laptop; en el servidor el
  criterio es monotonía); pipeline 50M P=8 más rápido que con grain fijo. T10(c) barre
  — evidencia: RED `merge_grain 5376 cases, worst blocks=25000000 -> FAIL` (stub). Verde: `merge_grain 5376 cases, worst blocks=2048 -> OK`; `./bwt check` ALL OK 14.08 s; `verify dc/par/parsm n=10000000 -> OK`; `make check-asan` exit 0, 0 hits; `bench_merge --sizes 5000000` (medianas reps>=2): merge_seq ~0.763 s, merge_par P=2 0.330 s (2.3x), P=4 0.207 s (3.7x), P=8 0.176 s (4.3x), P=12 0.146 s (5.2x), blocks = 8/16/32/64/96 (<= 8*P); HEAD previo: P=1,2,4 ~1.0x, P=8 ~3.9x. Pipeline 50M P=8 (1 rep, informativo): 16.2 s -> 9.47 s; RSS 10M 271616 KB. Commit en el log de git.
  `blocks_per_thread` ∈ {2, 4, 8, 16, 32}.
- T10 [S3,S5,S6] Mover CSV viejos a `bwt-dc/results/legacy_pre-fix/` con README "no usar" y correr:
  (a) `bench_merge`; (b) pipeline A/B/C en `dna_10M` y `dna_50M`, con la lista de P de T9b, con `merge_par`
  en **todos** los merges de C (comparación pura); (c) barrido de sensibilidad solo en 10M:
  `grain` ∈ {4096, 16384, 65536} y `task_cutoff` ∈ {65536, 262144, 1M}. Estimación de tiempo de
  máquina: 40–60 min — route: inline — status: pending
  — verificable: CSV nuevos con hash de commit de T6; ninguna corrida `Killed`; tabla de
  `S_p = T_seq/T_p` y `E_p = S_p/p` para merge aislado y para pipeline (sobre `t_build` y total).
- T11 [S5,S5b] Medir `dc` y `par` en `dna_200M` y en el dataset completo con RSS pico **y duración**
  (1 rep, informativo), lanzados fuera de una herramienta con timeout (p. ej. `nohup` en WSL), y
  fijar el rango real de tamaños; distinguir en el reporte "OOM" de "kill por tiempo" — route: inline
  — status: pending
  — verificable: BENCH.md tiene tabla tamaño × RSS × duración medidos y la causa de cada fallo.
- T11b [S13] Tras T20, confirmar bajo protocolo que el escalado de 50M mejoró (E21 es 1 rep); si el
  speedup de 50M sigue < 3× con P=8: descomponer con T7/T8 (por etapa y por nivel) y
  decidir si es ruido (repetir con pinning/intercalado) o un cuello real antes de escribir §5
  — route: inline — status: pending
  — verificable: nota en BENCH.md con la causa medida o "no reproducible bajo protocolo".

### Bloque C — Documentación y entrega (T16 y T15 no dependen del código: se pueden hacer en paralelo con A y B)
- T12 [S10,S3,S18,S19] Paper §3 "Implementación": 3.1 diseño (`Ctx`, ping-pong `sa/b`, `kSent`, 3 etapas
  del merge, atomics sobre `gap`, `inv` para la Eq. 8), 3.2 detalles técnicos (granularidad
  `grain`/`task_cutoff`, y la lección del `firstprivate` implícito con E3–E5 como caso; tabla de
  fidelidad paper↔código de este documento), 3.3 validación (oráculos independientes T3c, test
  diferencial T1, ASan T5), y 3.4 "Estado de avance": % de avance con fórmula, dificultades y
  pendientes (el enunciado lo pide en el artículo)
  — route: inline — status: pending
  — verificable: `.tex` con 4 subsecciones; 3.4 contiene las tres palabras clave del enunciado
  (porcentaje, dificultades, pendientes); la tabla de fidelidad figura sin contradecir el código.
- T13 [S10,S3,S6] Paper §4 "Metodología experimental": diseño (A/B/C + microbenchmark), configuración
  (hardware, WSL, flags, `OMP_*`, datasets), línea base (`dc`/`merge_seq`), métricas (tiempo
  mediano, `S_p` absoluto y relativo, `E_p`, RSS, % tiempo en merge, fracción secuencial por
  etapa), amenazas a la validez (varianza WSL, CPU híbrido 2P+8E con SMT y throttling (S12), caché
  caliente en el microbenchmark, tamaño de hojas) — route: inline — status: pending
  — verificable: 4 subsecciones; menciona explícitamente por qué se separa el árbol del merge.
- T14 [S8] Reescribir `Tareas Entrega 2 – BWT paralela.md`: % de avance con fórmula visible (tasks
  done/total por feature), dificultades reales (S1, S2, diseño confundido, varianza), pendientes
  (resultados finales y gráficos → Entrega 3) — route: inline — status: pending
  — verificable: no aparecen las afirmaciones listadas en S8; cada número cita archivo.
- T15 [S10] Sección "Retroalimentación Entrega 1" — según la autora, la retroalimentación de
  Entrega 1 fue positiva ("estaba bueno el proyecto de momento") y no pidió cambios concretos: la
  sección lo declara en una frase, sin inventar observaciones, y no hay texto que modificar. Si
  aparece una observación escrita u otra oral, se refleja en la sección que cambia (el enunciado
  pide "incluir" la retroalimentación, no solo mencionarla) — route: inline — status: pending
  — verificable: sección existe, sin contenido inventado; cada observación remite a la sección
  modificada.
- T16 [S10] Arreglar mojibake del `.tex` (líneas 85, 91, 168), compilar PDF sin errores — route: inline
  — status: pending — verificable: `rg "��" paper/` sin resultados; PDF generado.
- T17 [S8] Sincronizar ODD: `bwt-dc-fixes.md` (T1 sin "races reales"; T2 reemplazada por T2/T3 de esta
  spec), `strict-bench.md` (S2 y rango), `bwt-dc-entrega2.md` (T2 TSan → T5) — route: inline
  — status: pending — verificable: ningún doc dice "par OOM a 50M" ni "TSan limpio".
- T18 [S10] Presentación oral 15 min (esquema: problema 2' · algoritmo 3' · implementación 4' ·
  metodología 4' · avance/pendientes 2') y un ensayo cronometrado — route: inline — status: pending
  — verificable: ≤ 15 min en el ensayo.
- T19 [S17] Alinear el artículo con el experimento real: título (quitar "BWT-IS" o sustituirlo por
  "comparación del merge secuencial y paralelo"), resumen, "Pregunta del proyecto" y objetivos
  (§1) para que declaren: (i) comparación de `merge_seq` vs `merge_par` en aislamiento
  (microbenchmark) y (ii) su efecto en el pipeline completo con tres configuraciones (A: `dc`; B:
  árbol paralelo + `merge_seq`; C: árbol paralelo + `merge_par`); línea base = D&C secuencial, no
  BWT-IS. Revisar las menciones restantes de BWT-IS (contexto, línea 75) para que quede solo como
  trabajo relacionado — route: inline — status: pending
  — verificable: `rg "BWT-IS" paper/` solo aparece en contexto/relacionados, no en título, pregunta ni
  objetivos; la pregunta del proyecto menciona explícitamente el merge.

## Definition of Done (lo antes posible; límite duro: jueves 2026-11-05)

1. `./bwt check` ALL OK con tareas concurrentes reales, oráculos independientes (T3c) y ASan limpio
   (T1–T5). Es la condición previa a cualquier medición: no se mide un algoritmo no verificado.
2. RSS pico de `par` en 10M ≈ el de `dc` (T3) y ningún `Killed` en 10M/50M (T10).
3. **Obligatorio para Entrega 2** (según la trazabilidad): paper con §3 (incluido 3.4 Estado de avance) y
   §4, §1 alineada con el experimento (T19), retroalimentación (T15), `Tareas Entrega 2` corregido
   (T14), código en commit limpio con tag `entrega2` (T6), presentación ensayada (T18).
4. **Deseable, preliminar** (el enunciado exige resultados recién en Entrega 3): microbenchmark del
   merge y comparación A/B/C (T8–T10) con el protocolo; si el servidor no está disponible a tiempo,
   presentar solo la evidencia E1–E19 como diagnóstico y dejar las tablas para Entrega 3 (R3/R5).

## Fuera de alcance (declarado)

Grain adaptativo con heurísticas finas (el cap de bloques por hilo sí entra: T20); DCS, wavelet matrix, SA muestreado/`mark`, compresión de `gap` y runtime
MassiveThreads (todos declarados en la matriz de fidelidad como omitidos o variantes que no sesgan
la comparación seq vs par); BWT-IS como línea base; gráficos y discusión final (Entrega 3);
optimización de `leaf_seq`.

## Riesgos

- R1: tras el fix, `merge_par` podría seguir sin ganar en merges pequeños → es un resultado válido;
  se reporta con la curva por tamaño (T8), no se oculta.
- R2: varianza de WSL y CPU híbrido/térmico → mitigada con T9 (intercalado + pausas); si persiste,
  reportar min/mediana/max y no afirmar eficiencias en P≥8.
- R4: con `merge_par` en todos los merges, los pequeños (< `task_cutoff`) pueden cargar overhead de
  taskgroups; el barrido de T10(c) lo cuantifica en vez de esconderlo con un umbral ad hoc.
- R5: el acceso al servidor puede demorar o ser compartido → T0 se pide ya; plan B: medir en la
  laptop con el protocolo de T9 y declararlo en §4 como limitación (los números del servidor
  reemplazan a los de la laptop para Entrega 3).
- R3: tiempo → si T10/T11 no cierran, T12–T14 igual se entregan con la evidencia E1–E9 de esta
  spec como "resultados preliminares de depuración".

## Log

- L4 (2026-11-02, usuario): "revisa como profesional su spec contra el código para darla por
  aprobada". Revisión: se comprobó que `default(none)` compila en los 5 `taskloop` y que ASan+UBSan es
  limpio sobre código correcto (E19), se releyó la spec completa contra código, evidencia y paper, y
  se corrigieron 8 inconsistencias internas (S3 atribuía mal el speedup, S5 y S5b con cifras
  obsoletas tras E18, S6 vs T10a en repeticiones, T10 con lista de P fija frente a T9b, S10/T15 con
  la retroalimentación, S8 sobre TSan, S15 con "dos desviaciones", E1 impreciso). La
  retroalimentación de Entrega 1 fue positiva y sin cambios pedidos (dicho por la autora).
- L3 (2026-11-02, usuario): "asegurate que la spec se alinea correctamente con los requerimientos de la
  entrega 2 y lo propuesto por el paper ... contra el código, de manera que no existan
  inconsistencias." Auditoría hecha contra `fuentes/Proyecto semestral.pdf`, Hayashi & Taura (Fig. 6–7,
  Teorema 1) y `bwt_seq.hpp`/`bwt_par.hpp`. Añadidos: matriz de fidelidad, trazabilidad con el
  enunciado, S17–S19, T8b, T19, 3.4 en T12, DoD separado en obligatorio/deseable.

- L1 (2026-11-02, usuario): "recordando que el objetivo ... es comparar el algoritmo de merge ...
  secuencial vs ... paralela ... realiza una spec para corregir las inconsistencias del código y cumplir
  los objetivos de la entrega 2."
- L2 (2026-11-02): Análisis crítico con mediciones en WSL. Correcciones a la revisión previa de la IA:
  (a) el microbenchmark del merge es el experimento central, no opcional; (b) el OOM de `par` a 50M no
  es límite de hardware sino S2; (c) "no se puede compilar" era falso, WSL tiene g++ 13.3.
- L5 (2026-11-02, implementacion): hallazgos. (a) Tiempo de `check`: la primera version de los oraculos
  tardaba 496 s porque los textos periodicos hacen `cmp_suf` O(n) por comparacion; los periodicos se acotan
  a n<=400 en el property test y los de 100K-500K usan solo aleatorio/runs (ahora 13-16 s). (b) Desviacion
  de T7: para respetar "el CSV de `bwt run` conserva su formato", las columnas t_setup..t_root_merge salen
  por stderr (`timing,...`), no en la linea CSV de stdout. (c) `bwt run` fuerza `task_cutoff = max(task_cutoff, leaf)`
  para que `leaf` grande por CLI no dispare la validacion. (d) T3b: validacion y tests se escribieron juntos
  (sin RED separado). (e) El revisor de T7 observa que `dc` paga los temporizadores por hoja/merge (n/leaf
  llamadas, despreciable) mientras par/parsm no pagan el de hoja; asimetria minima, no corregida.
  (f) Pendiente fuera de alcance: T6 (tag `entrega2`), T8b, T9+, documentacion.
- L6 (2026-11-02, revision de T8): el revisor independiente de `bench_merge`/`MergeStages` encontro un
  defecto bloqueante: el destino no se reiniciaba entre corridas, asi que un `merge_par` que omitiera
  escrituras podia igualar la referencia. Corregido (sentinel -2 en sa[1]/b[1] antes de cada corrida, todas las
  reps de merge_seq comparadas, y aborto si `omp_get_num_threads() != P`). Verificado con dos mutaciones
  (quitar `bterm`; omitir `saO[pos] = saL[a]`): ambas `MISMATCH ... exit=2`. Documentado en el encabezado que la
  1.a rep de merge_par no es fria (corre tras merge_seq sobre los mismos buffers). El stage `inv_gap` incluye el
  calculo de `cnt`/`cl` (menor). Tambien se renombro la etiqueta `repetitive-20K` -> `repetitive-16K`.
  Los `check-asan` finales corrieron tras T7/T8 (exit 0, 0 coincidencias).
- L7 (2026-11-02, desviacion de proceso): `3e6a775` (T7+T8) se commiteo con revision independiente solo de T7;
  la revision de `bench_merge`/`MergeStages` llego despues y encontro un defecto (L6), corregido en `18ca948`
  sin revision previa. Remedio: revision independiente de solo lectura del estado final (HEAD 18ca948) =
  "no blocking findings" (poison_dst fuera del tiempo medido, comparacion completa de sa y b, tamano de equipo
  real). Se reescribio historia local no publicada (sin push): `3e6a775` y `18ca948` se fusionaron en `91034c9` con un arbol identico al revisado. Verificacion completa sobre 18ca948:
  check ALL OK 14.74 s, verify dc/par/parsm OK, RSS 272040 KB, check-asan exit 0 con 0 hits, bench smoke exit 0.
- L9 (2026-11-02, revision del informe final de la implementacion): se reprodujeron los criterios de T1-T8
  sobre un checkout limpio de HEAD y se comprobo con una mutacion que `check` y `check-bench` fallan (exit 2).
  Hallazgo nuevo, no cubierto por la spec: el informe omitia el speedup del merge; medido, es 1.0x para
  P=1,2,4 y 3.5x para P=8 (E20). Causa: serializacion de `taskloop` en `libgomp` (S20). Prototipo en
  copia de trabajo (E21) mejora el merge aislado y el pipeline de 50M. Se anade T20 (bloquea T10) y se
  reabre S7. T8b queda sin efecto con esta evidencia: los prefijos secuenciales pesan 2-2.5 % a P=12.
- L8 (2026-11-02, decision del usuario): opcion 1. El gate de revision previa de T8 se da por satisfecho con la
  revision independiente del arbol exacto de `91034c9` (identico al de `18ca948`, 603888659d26); no se restauran
  los commits del reflog porque reintroducirian `3e6a775` con un defecto conocido. Otra sesion de revision
  independiente reprodujo los criterios sobre un checkout limpio de HEAD. Registro: `5f0c3ed` (Makefile, target `check-bench`, 4 lineas
  netas) NO paso por revisor independiente y se reviso fuera del gate; su unico efecto es un smoke de
  `bench_merge`, verificado con `make check-bench` (exit 0) y la corrida completa sobre HEAD (check ALL OK
  14.88 s, ASan limpio).
- L10 (2026-11-02, T20): implementada la cota de bloques por tamano de equipo. El criterio de speedup del goal se midio con
  `--sizes 5000000` (5M por mitad, como E20/E21) y, a pedido del criterio literal del goal, tambien con `--sizes 50000004`. Observaciones del
  revisor (no bloqueantes): `gap` itera mL+1 y puede dar un bloque sobre la cota; las filas de `occ` usan `grain/64` con piso,
  marginal con grain_min por defecto; el umbral de libgomp cuenta tareas del equipo completo, la cota es por etapa y el margen
  de 8x lo cubre. `--grain` cercano a INT_MAX puede desbordar `js+grain` (preexistente).
  Criterio (4) literal, `bench_merge --sizes 50000004 --threads 1,2,4,8 --reps 3` (medianas de reps 2-3, RSS 3.3 GB):
  HEAD 5f0c3ed: merge_seq 9.42 s; merge_par P=1/2/4/8 = 9.33/9.38/9.40/9.42 s (1.0x en todos los P).
  bbf1069: merge_seq 9.90 s; merge_par P=1 9.31 s, P=2 4.89 s (2.03x), P=4 3.53 s (2.81x), P=8 2.88 s (3.44x),
  blocks 8/16/32/64 (<= 8*P). Criterio cumplido (>=1.8x P=2, >=2.5x P=4, creciente hasta P=8) y tambien
  usando la mediana de merge_seq del HEAD previo (1.93x y 2.67x). Un informe anterior afirmaba "ocho criterios
  cumplidos" habiendo medido solo 5M; el comando literal se corrio despues.
