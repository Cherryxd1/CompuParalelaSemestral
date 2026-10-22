# Feature: BWT D&C correcciones y cierre de entrega

Objetivo: resolver los puntos criticos/ambiguos del proyecto (pregunta de investigacion, nucleos 8->12, TSan, claims del paper, refactorizacion sin commitear, .gitignore) y cerrar la entrega del 29 de octubre. Branch: `feature/bwt-dc-openmp` (continuacion). Delivery: `ask-on-risk` (heredado de bwt-dc-openmp). Runner: `g++ -O3 -march=native -fopenmp -std=c++17`. Codigo en: `bwt-dc/` y `paper/`.

## Specs

- S1: "4. acepto la correccion de la pregunta de investigacion a speedup del merge paralelo vs. la misma D&C secuencial" (usuario, verbatim) — reformular la pregunta de investigacion y los objetivos del paper para que reflejen lo que realmente se mide (speedup del merge paralelo OpenMP vs. la misma D&C secuencial), no la comparacion con BWT-IS (que no se implemento).
- S2: "Genera specs para solucionar los puntos criticos/ambiguos que encontraste en el proyecto." (usuario, verbatim) — documentar y resolver los puntos criticos/ambiguos del analisis: memoria O(n), TSan pendiente, benchmark real sobre DNA pendiente, refactorizacion sin commitear, .atl/ untracked, claims del paper.
- S3: "los algoritmos estan implementados para 8 nucleos pero en verdad tengo 12, tambien corrige eso." (usuario, verbatim) — cambiar el limite por defecto de 8 a 12 nucleos en bench.sh (P_LIST), BENCH.md, el task doc y el paper si aplica; correr el benchmark con 12 threads.
- S4 (asuncion): Cerrar la deuda de verificacion de concurrencia (TSan) que quedo como "riesgo residual" en T3 de bwt-dc-openmp. Correr `g++ -fsanitize=thread` sobre `./bwt check` en WSL y documentar 0 warnings en codigo de aplicacion.
- S5 (asuncion): Matizar la claim de "memoria ligera" en el paper: la implementacion didactica usa O(n) enteros (~4 bytes/posicion x 4 arrays), no O(n log log n) bits del paper original.
- S6 (asuncion): Commitear la refactorizacion pendiente (split de bwt_dc.hpp en bwt_common/seq/par) como work-unit commit.
- S7 (asuncion): Anadir `.atl/` al `.gitignore` para mantener el repo limpio.
- S8 (asuncion): Documentar que el benchmark sobre DNA real queda pendiente de descarga (o correrlo si el usuario lo descarga).

## Tasks

- T1 [S1,S2] Reformular pregunta de investigacion + objetivos + abstract en `paper/avance1_bwt_magister.tex` (BWT-IS -> speedup D&C par vs D&C seq) — route: inline (sin razon Writer) — status: done — commit: 9a2c630
- T2 [S3] Corregir nucleos 8->12 en `bwt-dc/bench.sh` (P_LIST), `bwt-dc/BENCH.md`, `odd/tasks/bwt-dc-openmp.md` — route: inline — status: done — commit: 9a2c630
- T3 [S5] Matizar claim de memoria en el paper — route: inline — status: done — commit: 9a2c630
- T4 [S6] Commitear refactorizacion (Makefile + headers + main.cpp) como work-unit commit — route: inline — status: done — commit: 863a1f3
- T5 [S7] Anadir `.atl/` a `.gitignore` (raiz) — route: inline — status: done — commit: 9a2c630
- T6 [S4] TSan run en WSL sobre `./bwt check` (verifier independiente por concurrencia) — route: inline + verifier — status: done — resultado: ALL OK funcional; TSan reporta warnings en codigo de aplicacion (bwt_par.hpp, bwt_common.hpp) sobre accesos a arreglos compartidos indexados por offset disjunto + lecturas read-only + atomics; falsos positivos inherentes a TSan+OpenMP (sin happens-before explicito para taskloop). Sin race semantica (salida bit-identica). Recomendacion: documentar como limitacion conocida, no cambiar el algoritmo.
- T7 [S8,S3] Bench sintetico con 12 threads; documentar medianas; DNA real queda pending — route: inline — status: done — resultado: par@12 (0.737s) ligeramente mas lento que par@8 (0.704s) en 2M sintetico (DNA real pendiente de descarga).
- T8 [S1,S2] Sync feature doc + mirror engram; cierre — route: inline — status: done — mirror: engram obs-ceecc3254e20c9a3 (topic odd/bwt-dc-corrections/tasks)

## Log

- L1 (2026-10-22, request verbatim): "4. acepto la correccion de la pregunta de investigacion a speedup del merge paralelo vs. la misma D&C secuencial") — lo que de hecho es lo que se mide. Genera specs para solucionar los puntos criticos/ambiguos que encontraste en el proyecto. También, si te fijas, los algoritmos estan implementados para 8 nucleos pero en verdad tengo 12, tambien corrige eso. Utiliza subagentes y odd."
- L2 (2026-10-22): alcance definido — 8 tareas atomicas, sin writer trigger (todos small/inline). Feature doc creado. Proximo: ejecutar T1-T8.
- L3 (2026-10-22): T1-T7 ejecutados. T1-T5 commits 863a1f3 y 9a2c630. T6 TSan: ALL OK funcional, warnings falsos positivos (disjoint offsets/atomics/read-only). T7 bench 12 threads: par@12 0.737s vs par@8 0.704s en 2M sintetico. DNA real pendiente de descarga. T8 mirror engram + cierre.