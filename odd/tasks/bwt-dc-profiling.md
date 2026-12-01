# Feature: Perfilado instrumentado BWT D&C (rama profiling)

Objetivo: instrumentar (solo bajo `-DPROFILE`) la BWT D&C secuencial y paralela para medir fases,
frecuencia de fusiones, comparaciones y límites Amdahl, sin cambiar la lógica ni la salida del build
normal. Entregar SOLO datos medidos (CSV + tablas markdown con unidades). Branch: `profiling`.
Runner: `g++ -O3 -march=native -std=c++17 -Wall -Wextra -fopenmp -Isrc` (normal) y `+ -DPROFILE`.
Entorno de medida: WSL2 Ubuntu 24.04, g++ 13.3.0, 12 CPUs (i7-1255U, 6c/12t), 11 GiB RAM.

## Specs

- S1: Instrumentación exclusivamente dentro de `#ifdef PROFILE`; el build normal no cambia su
  comportamiento ni su salida.
- S2: Salida BWT con `-DPROFILE` byte-idéntica a la sin instrumentar (`cmp` sobre volcado binario),
  para dc y par.
- S3: `bwt verify` OK sobre `dna_10M` y `dna_50M` antes de medir.
- S4: Perfil secuencial dc: preparación, hojas, fusión (gap setup, binsearch, extensión Ec.3, escritura),
  finalización, total; suma de fases vs total. Indicar si merge_seq hace suma prefija.
- S5: Frecuencia de fusiones dc: total fusiones/hojas (hojas−1), por nivel (raíz=0), sobre/bajo
  task_cutoff, comparaciones de sufijos y caracteres comparados (total/promedio/máx).
- S6: Amdahl en par: prep, Etapa 2 (suma prefija) y finalización con P=1 y P=12 y % sobre T_dc;
  f secuencial; S(P) y Karp-Flatt e(P) para P=1,2,4,8,12.
- S7: Tiempos dc y par (P=1,2,4,8,12) en 10M y 50M, mediana de 5 corridas (1 warmup descartado),
  memoria pico (`/usr/bin/time -v`).
- S8: `perf record -g` sobre dc 10M sin `-DPROFILE` y top 10 por %; si no es medible, declararlo.
- S9: Reproducibilidad: commit hash, flags, comandos exactos, leaf/grain/task_cutoff/blocks_per_thread.
- S10: Protocolo: OMP_PROC_BIND=close, OMP_PLACES=cores, orden de configuraciones alternado,
  medir sobrecosto del cronómetro (llamada vacía x N), reportar anomalías (>10% variación, etc.).

## Tasks

- T1 [S1,S4,S5,S6] Escribir instrumentación `-DPROFILE` en headers + comando `prof`. route: inline. status: done
- T2 [S1,S9] Makefile: target `bwt_prof` sin tocar `bwt`. route: inline. status: done
- T3 [S2,S3] Build normal + prof; `bwt verify` 10M/50M; volcado BWT y `cmp` (dc y par). route: inline + verify. status: done
  — evidencia: `bwt check` ALL OK (normal y prof); `bwt verify` dc/par/parsm OK en 10M y 50M; `cmp` IDENTICAL en dc 10M/50M, par 10M P=4/P=12, par 50M P=8.
- T4 [S10] Medir sobrecosto del cronómetro (steady_clock vacío x N). route: inline. status: done
  — evidencia: `profiling/results/timer_overhead.txt`: 20.88 ns/llamada, 43.56 ns/par (N=10^7, baseline 2.21 ns).
- T5 [S4,S5,S6] Campaña PROFILE (dc 10M/50M; par P=1,12 10M/50M) 1 warmup + 5 reps. route: delegated. status: pending
- T6 [S7] Campaña tiempos limpios (dc + par P=1..12, 10M/50M) 1 warmup + 5 reps + RSS. route: delegated. status: pending
- T7 [S8] perf record -g dc 10M (sin PROFILE) top 10; o declarar no medible. route: delegated. status: pending
- T8 [S4-S10] Agregar CSV → tablas markdown, anomalías, resumen. route: delegated + inline. status: pending

## Log

- L1 (2026-11-26, request verbatim): "Trabaja en una rama nueva (profiling). NO cambies la lógica del
  algoritmo; solo agrega instrumentación bajo la macro -DPROFILE ... Entrega SOLO datos medidos (CSV +
  tablas markdown con unidades). No interpretes ni estimes; si algo no se puede medir, dilo. ...
  [protocolo completo: perf secuencial dc, frecuencia de fusiones, Amdahl, tiempos, perf record -g]".
- L2 (2026-11-26, usuario): "utiliza subagentes de opencode".
- L3 (2026-11-26): entorno WSL2, perf NO instalado y sudo con contraseña; se intentará extracción sin
  root, si falla se declara no medible (S8). Datasets dna_10M y dna_50M presentes.
