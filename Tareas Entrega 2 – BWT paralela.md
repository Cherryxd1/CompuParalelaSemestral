# Entrega 2: implementación y artículo

BWT paralela con OpenMP. Entrega el 29 de octubre.

## Porcentaje de avance

**Estimación: ~60%.**

Base del cálculo (tasks `done` vs. no terminadas en los 5 documentos ODD del proyecto):

- `bwt-dc-openmp.md` (implementación base): T0-T4 — 5/5 done.
- `bwt-dc-corrections.md` (correcciones T1-T8): T1-T8 — 8/8 done.
- `bwt-dc-fixes.md` (fixes del merge paralelo): T1, T2 y T3 done (races del merge corregidas con barreras `taskwait`, memory pool de `occ` y `task_cutoff` implementados); T4 cerrada como `documented-limitation` (no es bug, es alcance no cubierto); T5-T8 siguen `pending`.
- `bwt-dc-datasets.md`: T1-T3 done (generación de datasets 10M/50M/full); T4 (bench mediano) quedó `running` en background sin cierre confirmado, T5 `pending`, T6 `failed` (OOM en dataset grande), T7 `pending`.
- `bwt-dc-strict-bench.md` (comparación estricta dc vs. par con mismos P): las 4 tasks siguen `pending`, no se ha iniciado ninguna.

En conjunto: el núcleo algorítmico (D&C secuencial, D&C paralelo con OpenMP, corrección de las race conditions, benchmark básico y generación de datasets por escala) está completo y validado. Lo que falta es sobre todo la capa de evidencia experimental rigurosa para el paper: microbenchmark aislado del merge, comparación estricta con los mismos recursos, y la actualización final del artículo con esos resultados.

## Dificultades

- **Race conditions en el merge paralelo (`merge_par`)**: se detectaron dos condiciones de carrera reales durante la auto-revisión crítica del proyecto — (1) el prefijo secuencial de `occ` se leía concurrentemente desde el taskloop de Stage 1 sin barrera, y (2) la inicialización de `inv` en un `taskgroup` separado no estaba sincronizada con Stage 1, que lee `inv[mid]` e `inv[s]`. Ambas requirieron una ronda adicional de corrección (barreras `#pragma omp taskwait`) antes de poder considerar el merge paralelo confiable para esta entrega (`odd/tasks/bwt-dc-fixes.md`, specs S1/S2, tasks T1).
- **OOM confirmado al intentar correr el dataset grande (385 MB) en WSL con 12 GB de RAM**: el esqueleto didáctico necesita del orden de 10 GB para procesar 385 MB de entrada, y el pico de memoria supera los 12 GB disponibles, lo que provocó que el OOM killer matara el proceso `./bwt run dc` (`odd/tasks/bwt-dc-datasets.md`, task T6). Esto limita en la práctica el tamaño máximo de dataset que se puede benchmarkear en el hardware disponible.
- **Memoria no acotada en el merge paralelo por recursión concurrente**: antes del fix, `occ` se alocaba por cada llamada a `merge_par` (O(mL × sigma/64)); con múltiples merges concurrentes en la recursión paralela esto generaba explosión de memoria. Se resolvió con un memory pool pre-alocado en `Ctx` (`occ_pool`), reutilizado entre llamadas (`odd/tasks/bwt-dc-fixes.md`, spec S3, task T2).
- **Overhead de creación de tasks**: para entradas grandes (p. ej. n=10M), crear tasks hasta el `leaf` fijo generaba cientos de tasks adicionales con overhead no despreciable. Se introdujo un `task_cutoff` separado para forzar ejecución secuencial en merges por debajo de ese umbral (`odd/tasks/bwt-dc-fixes.md`, spec S4, task T3).
- **Verificación de concurrencia con TSan ruidosa**: ThreadSanitizer sobre `./bwt check` reportó warnings en el código de aplicación (`bwt_par.hpp`, `bwt_common.hpp`), pero correspondían a falsos positivos conocidos de TSan + OpenMP (accesos a arreglos compartidos por offsets disjuntos, lecturas read-only, atomics) — sin TSan explícito de happens-before para `taskloop`. La salida sigue siendo bit-idéntica entre versión secuencial y paralela, por lo que se documentó como limitación conocida de la herramienta, no del algoritmo (`odd/tasks/bwt-dc-corrections.md`, task T6).
- **`grain` fijo no escala**: el parámetro `grain=16384` es fijo y la rama adaptativa planeada (`grain = max(1024, mR / (P*4))`) nunca se activa porque el valor por defecto de `Params::grain` siempre es mayor que cero. Se evaluó y se decidió no corregirlo para esta entrega: no es una race condition ni un bug de memoria, es alcance no cubierto, documentado como limitación conocida (`odd/tasks/bwt-dc-fixes.md`, task T4, `documented-limitation`).

## Temas pendientes

- **Microbenchmark aislado del merge** (`bwt-dc/src/bench_merge.cpp`): medir únicamente `merge_seq` vs. `merge_par` con inputs simulados (SA ordenado + códigos BWT), sin las hojas de ordenamiento, para aislar el verdadero costo/beneficio de la paralelización del merge (`odd/tasks/bwt-dc-fixes.md`, task T5, `pending`).
- **Extender la verificación de determinismo** (`check_par_determinism`) a más configuraciones de P (1, 2, 4, 8, 12) y a casos edge de alta contención en los atomics de `gap` (`odd/tasks/bwt-dc-fixes.md`, task T6, `pending`).
- **Correr el microbenchmark aislado en varios tamaños** (100K, 500K, 1M, 5M) y generar la tabla LaTeX correspondiente para el paper (`odd/tasks/bwt-dc-fixes.md`, task T7, `pending`).
- **Comparación estricta dc vs. par con los mismos recursos (mismo P)**: benchmark de `dna_10M` (P=1,2,4,8,12), `dna_50M` (P=1,2,4,8) y `dna_200M` solo con dc (par hace OOM), consolidando todo en una tabla LaTeX con nota de la limitación de memoria. Ninguna de las 4 tasks de este documento se ha iniciado (`odd/tasks/bwt-dc-strict-bench.md`, T1-T4, todas `pending`).
- **Benchmark del dataset mediano (50M) y grande**: el bench de 50M quedó corriendo en background sin confirmación de cierre, y el dataset completo (385 MB) sigue bloqueado por el OOM ya reportado; falta decidir y documentar el tamaño máximo real que soporta el hardware (`odd/tasks/bwt-dc-datasets.md`, tasks T4, T6, T7, `pending`/`failed`).
- **Actualizar el paper con nota de limitaciones y resultados finales**: incorporar los resultados del microbenchmark aislado y de la comparación estricta, además de la nota explícita sobre las limitaciones didácticas (sin DCS/wavelet/SA muestreado, `leaf_seq` O(n² log n) domina, y que el merge paralelo puede tener overhead mayor que la ganancia en ciertos tamaños) (`odd/tasks/bwt-dc-fixes.md`, spec S8, task T8, `pending`).
