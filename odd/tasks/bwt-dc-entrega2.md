# Feature: Cierre Entrega 2 (implementación + artículo)

Objetivo: dejar el repo y el paper en estado entregable para Entrega 2 (29-oct), cuyo foco es
avance de implementación (% avance, dificultades, pendientes) y metodología experimental
(diseño, configuración, línea base, métricas) para la comparación D&C merge secuencial vs
paralelo. Branch: `feature/bwt-dc-openmp`. Delivery: `ask-on-risk`. Deadline: 2026-10-29.
Fuentes: `odd/tasks/bwt-dc-fixes.md`, `bwt-dc/BENCH.md`, `paper/avance1_bwt_magister.tex`,
`bwt-dc/src/bwt_par.hpp`, `"Tareas Entrega 2 – BWT paralela.md"`.

## Specs

- S1: "`bwt-dc-fixes.md` describe T1-T3 como `pending` pero el código ya las resuelve
  (`taskwait` en bwt_par.hpp:58-59,70-71; `occ_pool` en 28-33; `task_cutoff` en 140-141).
  El doc debe reflejar el estado real del código, citando línea exacta como evidencia."
- S2: "No existe verificación TSan reciente sobre el binario actual con las barreras puestas.
  La corrección del merge paralelo —base de toda la comparación seq vs par— necesita
  evidencia reproducible, no una afirmación en prosa."
- S3: "El grain adaptativo (S5/T4 de fixes.md) es código muerto: `active_p` nunca activa la
  rama adaptativa porque `Params::grain` por defecto es >0 (bwt_common.hpp:18). Esto no es
  un bug de concurrencia, es una decisión de alcance no implementada; debe quedar explícita
  como limitación, no como deuda técnica ambigua."
- S4: "El paper (`paper/avance1_bwt_magister.tex`) no tiene sección 'Implementación' pese a
  que el enunciado de Entrega 2 la exige explícitamente (decisiones de diseño, detalles
  técnicos relevantes, validación y testing)."
- S5: "El paper no tiene sección 'Metodología Experimental' pese a ser el foco declarado de
  esta entrega (diseño del proceso, configuración de pruebas, línea base, métricas). El
  contenido ya existe disperso en `BENCH.md` y debe trasladarse/formalizarse ahí."
- S6: "El dataset de 200M/385M produce OOM confirmado (`results_full.csv`: Killed). La
  metodología experimental debe declarar explícitamente el rango de tamaños válido para la
  comparación (10M-50M) en vez de omitir la limitación."
- S7: "El archivo raíz `'Tareas Entrega 2 – BWT paralela.md'` es un placeholder de 3 líneas.
  El enunciado exige declarar % de avance, dificultades y temas pendientes explícitamente;
  hoy no existe en ningún lugar del repo."
- S8: "No hay evidencia de que la retroalimentación de Entrega 1 (oral o escrita) esté
  incorporada en ningún documento, pese a ser requisito explícito del enunciado."

## Tasks

- T1 [S1] Actualizar `bwt-dc-fixes.md`: cambiar status de T1, T2, T3 a `done`, agregando una
  línea de evidencia por task citando archivo:línea del fix ya presente en código —
  route: inline — status: pending
  — verificable: diff del doc muestra las 3 líneas `status: done` + cita de evidencia.

- T2 [S2] Compilar con `-fsanitize=thread`, correr `./bwt check` con el caso de alta
  contención (8000 'a's) en P=1,2,4,8,12, guardar salida completa en
  `bwt-dc/tsan_entrega2.log` — route: inline — status: pending
  — verificable: el archivo de log existe y no contiene la cadena
  `WARNING: ThreadSanitizer`.

- T3 [S3] En `bwt-dc-fixes.md`, cambiar T4 (grain adaptativo) de `pending` a
  `documented-limitation`, con una línea explicando por qué queda fuera de alcance para
  esta entrega — route: inline — status: pending
  — verificable: la línea existe y el status del doc ya no dice `pending` para T4.

- T4 [S4] Redactar sección "3. Implementación" en el paper con sus 3 subsecciones
  (Decisiones de diseño, Detalles técnicos relevantes, Validación y testing), citando como
  evidencia `bwt_common.hpp`/`bwt_par.hpp`/`bwt_seq.hpp` y el resultado de T2 (TSan limpio)
  — route: inline — status: pending
  — verificable: el `.tex` tiene las 3 subsecciones y al menos una referencia concreta a
  `check_par_determinism` o al log de TSan.

- T5 [S5] Redactar sección "4. Metodología Experimental" en el paper con sus 4 subsecciones
  (Diseño experimental, Configuración de pruebas, Línea base, Métricas), trasladando y
  formalizando el contenido ya existente en `BENCH.md` — route: inline — status: pending
  — verificable: el `.tex` tiene las 4 subsecciones pedidas por el enunciado.

- T6 [S6] Dentro de "Metodología Experimental", agregar un párrafo de alcance/limitaciones
  de memoria: rango de tamaños válido (10M-50M) y cita del resultado OOM en
  `results_full.csv` — route: inline — status: pending
  — verificable: el párrafo existe y cita el archivo de evidencia por nombre.

- T7 [S7] Completar `"Tareas Entrega 2 – BWT paralela.md"` con tres secciones: % de avance
  (derivado del estado real de `bwt-dc-openmp.md`/`bwt-dc-corrections.md`/`bwt-dc-fixes.md`
  tras T1), dificultades (OOM, histórico de races ya resueltas), y temas pendientes (T4-T8
  pendientes de fixes.md, `bench_merge.cpp`, `bwt-dc-strict-bench.md`) — route: inline —
  status: pending
  — verificable: las 3 secciones existen y ninguna queda vacía.

- T8 [S8] Agregar sección "Retroalimentación Entrega 1" en el doc de avance o en el paper,
  declarando explícitamente que no se recibió retroalimentación formal (escrita) de
  Entrega 1 — route: inline — status: pending
  — verificable: la sección existe y declara ese hecho en una frase, sin inventar
  contenido no recibido.

## Log

- L1 (2026-10-29, usuario): "como una profesional en computacion paralela revisa tu analisis
  y respuesta... genera specs para cumplir estos objetivos para la entrega 2 con tareas
  pequeñas y verificables." Correcciones clave encontradas en la revisión: las races S1/S2
  de `bwt-dc-fixes.md` ya estaban resueltas en código (doc desactualizado); solo S5 (grain
  adaptativo) sigue siendo deuda real. Specs S1-S8 creadas a partir de esa revisión.
