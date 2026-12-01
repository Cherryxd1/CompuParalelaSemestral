# Feature: BWT D&C bench estricto — comparación justa dc vs par

Objetivo: comparar merge secuencial (dc) vs merge paralelo (par) con **mismos recursos** (mismos P) en todos los tamaños donde ambos caben, reportando tiempo, speedup y eficiencia. Branch: `feature/bwt-dc-openmp`. Delivery: `ask-on-risk`. Runner: `g++ -O3 -march=native -fopenmp -std=c++17`.

## Specs

- S1 (usuario): "debemos ser estrictos en la comparacion de algoritmos, la idea esque con los mismos recursos, comparemos sus velocidades de ejecucion" — definir P_max común = máximo P que cabe en TODOS los tamaños donde ambos algoritmos completan.
- S2 (análisis): 10M soporta P=1..12; 50M soporta P=1..8; 200M solo dc. **P_max común = 8** (P=1,2,4,8).
- S3: Tamaños para comparación justa: `dna_10M` y `dna_50M` (ambos completan dc y par con P=1,2,4,8).
- S4: `dna_200M` solo dc (par OOM) — reporta límite de memoria.
- S5: Reps = 3 (mediana), warmup = 1, leaf=32768, grain=16384, OMP_PROC_BIND=close.
- S6: Subagent por tamaño (paralelismo de benchmarks independientes). Cada subagent: corre bench → python3 summary.py → devuelve JSON/texto.
- S7: Consolidar resultados en tabla LaTeX lista para paper + nota de limitación memoria.

## Tasks

- T1 [S1,S2,S3] Bench 10M con P=1,2,4,8,12 (3 reps) — route: delegated (subagent) — status: pending
- T2 [S1,S2,S3] Bench 50M con P=1,2,4,8 (3 reps) — route: delegated (subagent) — status: pending
- T3 [S4] Bench 200M solo dc (3 reps) — route: delegated (subagent) — status: pending
- T4 [S6,S7] Consolidar → tabla LaTeX + actualizar paper + task doc — route: inline — status: pending

## Log

- L1 (2026-10-22, usuario): "debemos ser estrictos en la comparacion de algoritmos, la idea esque con los mismos recursos, comparemos sus velocidades de ejecucion. me gusta la opcion a pero ten en cuenta mi correccion y dame los comandos para ejecutar la comparacion del merge secuencial vs el merge paralelo en terminos de tiempo de ejecucion. realiza esto con subagentes de opencode y odd"