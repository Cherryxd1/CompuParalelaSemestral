# Feature: BWT D&C datasets multi-tamaño y bench por escala

Objetivo: generar datasets de distintos tamaños a partir del DNA real (`data/dna`, 385 MB) para benchmarking por escala, documentarlos y correr el bench en los que soporta el hardware. Branch: `feature/bwt-dc-openmp`. Delivery: `ask-on-risk`. Runner: `g++ -O3 -march=native -fopenmp -std=c++17`. Codigo en: `bwt-dc/`.

## Specs

- S1 (verbatim usuario): "Genera diferentes datasets en base al que tenemos de diferentes tamanos. Uno pequeno, otro mediano, otro grande dependiendo de lo que soporte mi ram y mi hardware. el grande deberia utilizar todos mis recursos."
- S2 (asuncion): Datasets por prefijo (`head -c N`) de `data/dna`, sin modificar el original. Nombres: `data/dna_10M`, `data/dna_50M`, `data/dna_full` (symlink/copia del original).
- S3 (asuncion): Tamanos definidos por RAM disponible (WSL 7,6 GB, host 15,6 GB):
  - Pequeno: 10 MB (10.000.000 bytes) — iteracion rapida, cabe en cualquier RAM.
  - Mediano: 50 MB (50.000.000 bytes) — bench representativo, cabe en 7,6 GB.
  - Grande: dataset completo (385 MB) — requiere WSL con >=12 GB, usa todos los recursos.
- S4 (asuncion): Script `gen_datasets.sh` idempotente: verifica que `data/dna` existe, no sobrescribe sin confirmacion, imprime tamanos resultantes.
- S5 (asuncion): Documentar en `BENCH.md` los datasets, como generarlos y como correr el bench por tamano.
- S6 (asuncion): `.gitignore` para datasets generados (`data/dna_*`, `data/dna_full`).
- S7 (asuncion): Correr bench mediano (50M) con 3 reps y documentar medianas/speedup/eficiencia.
- S8 (asuncion): Correr bench grande (385M) si la RAM de WSL lo permite (>=12 GB).
- S9 (asuncion): Actualizar el paper con resultados por tamano y cerrar.

## Tasks

- T1 [S1,S2,S4] Crear `bwt-dc/gen_datasets.sh` (genera `dna_10M`, `dna_50M` por `head -c`; `dna_full` symlink) — route: inline — status: done — archivos: data/dna_10M (9.6MB), data/dna_50M (48MB), data/dna_full -> dna
- T2 [S5] Documentar datasets en `bwt-dc/BENCH.md` — route: inline — status: done
- T3 [S6] `.gitignore` para `data/dna_*` — route: inline — status: done
- T4 [S7] Correr bench mediano (50M), 3 reps, documentar — route: inline — status: running (background)
- T5 [S3,S8] Configurar WSL 12 GB (`.wslconfig` + `wsl --shutdown`) — requiere accion del usuario — route: inline — status: pending
- T6 [S8] Correr bench grande (385M) con WSL 12 GB - route: inline - status: failed - resultado: OOM incluso con 12 GB. El esqueleto didactico necesita ~10 GB para 385 MB y el pico supera los 12 GB (OOM killer mato ./bwt run dc). Ver T6b para el maximo que cabe.
- T7 [S9] Actualizar paper + task doc + commit — route: inline — status: pending

## Log

- L1 (2026-10-22, request verbatim): "ok, haremos lo siguiente. Genera diferentes datasets en base al que tenemos de diferentes tamanos. Uno pequeno, otro mediano, otro grande dependiendo de lo que soporte mi ram y mi hardware. el grande deberia utilizar todos mis recursos. genera una spec como una profesional ingeniera de software para desarrollarlo."
- L2 (2026-10-22): spec creada. Hardware: host 15,6 GB RAM, WSL 7,6 GB, 12 cores. Dataset original 385 MB. Plan: 10M (pequeno), 50M (mediano, cabe en 7,6 GB), 385M (grande, requiere WSL 12 GB). Proximo: T1-T3 (implementables ahora).