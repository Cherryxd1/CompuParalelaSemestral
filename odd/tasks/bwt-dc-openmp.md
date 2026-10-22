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

- T0 [S2,S6] Git init + branch `feature/bwt-dc-openmp` + carpeta `bwt-dc/` con Makefile mínimo — route: inline (sin razón Writer) — status: done — commit: e2bc4c6
- T1 [S2,S4,S6] Esqueleto C++ + BWT ingenua (solo n<=5000) + `check` contra oráculos fijos — route: inline (sin razón Writer) — status: done — commit: 94d4e45 — RED: sin binario (g++ ausente en PS, `./bwt-dc/bwt` inexistente); GREEN via WSL g++13.3: bananas$→sbnn$aaa OK, mississippi$→ipssm$pissii OK, límite n=5001 rechazado OK
- T2 [S1,S3,S4,S6] D&C secuencial: hoja sort + `gap` secuencial + fusión secuencial; ingenua solo n<=5000, D&C validado hasta 1M — route: inline (sin razón Writer) — status: done — commit: c6ef4c3 — GREEN: oráculos leaf={2,4,64} OK, edges dc==naive OK, build -Wall limpio, run dc gen:200k 0.046s
- T3 [S1,S3,S4,S6] OpenMP: `task/taskwait` + `gap` por bloques (cadena der-a-izq por bloque) + prefija SECUENCIAL obligatoria + escritura disjunta `a+P[a]`; verifica determinismo salida `sec==par1==par8` bit a bit + verificador independiente (riesgo concurrencia ítem 4) — route: inline + verifier (Verification trigger: concurrencia) — status: done — commit: c2ac536 — GREEN: check ALL OK @threads 1/2/8, caso contencioso repetitive-a OK, par8 1M ~0.16s vs dc ~0.26s. Bugs hallados y fixeados: (1) taskloop firstprivate copiaba vector occ → shared(occ)/shared(occ,cl); (2) Makefile sin dep bwt_dc.hpp. Verifier externo: subagent denegado por runtime → sustituto TSan: 0/283 warnings con ambos lados en código app (solo falsos positivos libgomp-task conocidos) + conteo inestable entre corridas (335/329/283) confirma ruido de runtime. Riesgo residual: aceptar sustituto o reverificar manual.
- T4 [S1,S3,S5,S6] Benchmark `run` CSV + guía dna (n fijo, p={1,2,4,8,12}, 1 warmup+5 reps, mediana, `OMP_PROC_BIND=close`, leaf/grain fijos) — route: inline (sin razón Writer) — status: done — commit: 4df6580 — GREEN: smoke P_LIST=1,2 gen:200k CSV bien formado, summary.py medianas+speedup OK (par2 S=1.707 E=0.853). Bug hallado: summary iteraba keys en vez de items. Binario y CSV ignorados (.gitignore).

## Log

- L1 (2026-10-15, request original verbatim): "Eres una experta en computación paralela. Analiza de manera critica y profesional el repositorio. Realizaremos mi proyecto semestral de computacion paralela de mi magister en ciencias de la computación. Hay poco tiempo para hacerlo, por lo que estamos siendo optimos y evitando la sobreingenieria. Mi paper base del cual se basa todo el trabajo es el paper en la carpeta fuentes. Primero que nada analizalo y comprendelo de manera profunda y profesional, luego, lee mi .tex que es el paper que estoy escribiendo como proyecto semestral. Mi objetivo es comparar la parte critica del algoritmo bwt, implementando su version secuencial vs su version paralela y comparando sus metricas de tiempo y optimizacion. Con esto como contexto, analiza los documentos y espera mis instrucciones."
- L2 (2026-10-15): alcance cerrado — C++17 + OpenMP, esqueleto D&C+gap sin estructuras comprimidas completas, memoria fuera, 4 tareas atómicas. Forecast: ~350 líneas autoría total, bajo umbral 400 → sin chain. Próximo: autorizar T1.
- L3 (2026-10-15, corrección verbatim): "verifica tus tareas como una experta en ingenieria de software y experta en computación paralela. Busca incongruencias." + "ok, corrigelo." — se aplican 7 fixes: oráculos fijos, cotas ingenua/D&C, determinismo salida (no tiempo), verifier T3 por concurrencia, leaf/grain fijos, prefija secuencial, ubicación `bwt-dc/` + T0 git.
- L4 (2026-10-15): T0 done en e2bc4c6 (repo init, identidad local Catalina, branch feature, bwt-dc/Makefile). Excepción test-first T0: sin RED runnable (solo scaffolding) → check estructural git status/branch.
- L5 (2026-10-15): feature completa T0-T4. Toolchain real: sin g++ nativo en PowerShell → todo se compila/corre vía WSL (g++13.3, 12 CPUs). Próximo: descargar dna Pizza&Chili a bwt-dc/data/dna, bench full p=1,2,4,8 ×5 reps, llevar medianas al paper. Push/PR: decisión de la usuaria.
