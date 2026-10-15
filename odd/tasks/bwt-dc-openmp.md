# Feature: BWT D&C secuencial vs paralelo (OpenMP)

Objetivo: comparar la fusión (parte crítica) secuencial vs paralela. Branch: `feature/bwt-dc-openmp` (crear al iniciar git). Delivery: `ask-on-risk`. Runner: `g++ -O3 -march=native -fopenmp -std=c++17`. Código nuevo en: `bwt-dc/` (ignorar `bwt_proyecto_parte1-3/` y `bwt_dc.hpp` raíz).

## Specs

- S1: "comparar la parte critica del algoritmo bwt, implementando su version secuencial vs su version paralela y comparando sus metricas de tiempo y optimizacion"
- S2: "implementarlo en C (o C++ cual sea mas conveniente) y con OpenMP" — decisión: C++17 por mapeo 1:1 al pseudocódigo OO del paper.
- S3: "mi objetivo, insisto, implementar el codigo de la sección critica de la BWT de manera secuencial y de manera paralela, para luego compararlos con sus respectivas metricas"
- S4: "de momento ignora codigo existente, haz como si no existiera codigo de momento y solo fijate en el codigo del paper fuente" — alcance: esqueleto D&C + gap + fusión, sin SA muestreado / wavelet completa / DCS (solo su idea, según .tex).
- S5: "sigamos de momento con que la memoria no la mediremos" — fuera de alcance: medición de RAM.
- S6: "sin utilizar sobreingenieria" + "verifica que tus tareas sean atomicas y verificables" — cada tarea cierra con un comando de verificación observado.
- Supuesto explícito: dataset `dna` Pizza&Chili + casos `bananas$` y `mississippi$` como oráculos (`bananas$ → sbnn$aaa`, `mississippi$ → ipssm$pissii`); métricas = tiempo, speedup `S_p=T1/Tp`, eficiencia `E_p=S_p/p`. Timing excluye IO/carga (solo algoritmo). `leaf=32768, grain=16384` fijos para speedup.

## Tasks

- T0 [S2,S6] Git init + branch `feature/bwt-dc-openmp` + carpeta `bwt-dc/` con Makefile mínimo — route: inline (sin razón Writer) — status: pending — commit: -
- T1 [S2,S4,S6] Esqueleto C++ + BWT ingenua (solo n<=5000) + `check` contra oráculos fijos — route: inline (sin razón Writer) — status: pending — commit: -
- T2 [S1,S3,S4,S6] D&C secuencial: hoja sort + `gap` secuencial + fusión secuencial; ingenua solo n<=5000, D&C validado hasta 1M — route: inline (sin razón Writer) — status: pending — commit: -
- T3 [S1,S3,S4,S6] OpenMP: `task/taskwait` + `gap` por bloques (cadena der-a-izq por bloque) + prefija SECUENCIAL obligatoria + escritura disjunta `a+P[a]`; verifica determinismo salida `sec==par1==par8` bit a bit + verificador independiente (riesgo concurrencia ítem 4) — route: inline + verifier (Verification trigger: concurrencia) — status: pending — commit: -
- T4 [S1,S3,S5,S6] Benchmark `run` CSV + guía dna (n fijo, p={1,2,4,8}, 1 warmup+5 reps, mediana, `OMP_PROC_BIND=close`, leaf/grain fijos) — route: inline (sin razón Writer) — status: pending — commit: -

## Log

- L1 (2026-10-15, request original verbatim): "Eres una experta en computación paralela. Analiza de manera critica y profesional el repositorio. Realizaremos mi proyecto semestral de computacion paralela de mi magister en ciencias de la computación. Hay poco tiempo para hacerlo, por lo que estamos siendo optimos y evitando la sobreingenieria. Mi paper base del cual se basa todo el trabajo es el paper en la carpeta fuentes. Primero que nada analizalo y comprendelo de manera profunda y profesional, luego, lee mi .tex que es el paper que estoy escribiendo como proyecto semestral. Mi objetivo es comparar la parte critica del algoritmo bwt, implementando su version secuencial vs su version paralela y comparando sus metricas de tiempo y optimizacion. Con esto como contexto, analiza los documentos y espera mis instrucciones."
- L2 (2026-10-15): alcance cerrado — C++17 + OpenMP, esqueleto D&C+gap sin estructuras comprimidas completas, memoria fuera, 4 tareas atómicas. Forecast: ~350 líneas autoría total, bajo umbral 400 → sin chain. Próximo: autorizar T1.
- L3 (2026-10-15, corrección verbatim): "verifica tus tareas como una experta en ingenieria de software y experta en computación paralela. Busca incongruencias." + "ok, corrigelo." — se aplican 7 fixes: oráculos fijos, cotas ingenua/D&C, determinismo salida (no tiempo), verifier T3 por concurrencia, leaf/grain fijos, prefija secuencial, ubicación `bwt-dc/` + T0 git.
