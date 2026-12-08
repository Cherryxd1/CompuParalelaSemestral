# Profiling of the BWT divide-and-conquer (dc / par)

All instrumentation lives under `-DPROFILE`. The normal `bwt` target is the same
algorithm and produces the same bytes; `bwt_prof` adds the `prof` command and the
counters. Nothing here changes the algorithm logic.

## Build

```bash
cd bwt-dc
make bwt          # normal build (no instrumentation)
make bwt_prof     # -DPROFILE build (prof command + counters)
```

Exact flags (from the Makefile):

```
g++ -O3 -march=native -std=c++17 -Wall -Wextra -fopenmp -Isrc src/main.cpp -o bwt
g++ -O3 -march=native -std=c++17 -Wall -Wextra -fopenmp -Isrc -DPROFILE src/main.cpp -o bwt_prof
```

## Output identity check (S2)

The emit harness dumps the raw BWT bytes; the `-DPROFILE` build must produce the
same bytes as the normal build (`cmp`). It is compiled outside the repo build:

```bash
g++ -O3 -march=native -std=c++17 -fopenmp -Isrc emit.cpp -o emit_noprof
g++ -O3 -march=native -std=c++17 -fopenmp -Isrc -DPROFILE emit.cpp -o emit_prof
./emit_noprof data/dna_10M out_np.bwt dc 32768 16384
./emit_prof   data/dna_10M out_p.bwt  dc 32768 16384
cmp out_np.bwt out_p.bwt
```

## Protocol

- Datasets: `data/dna_10M`, `data/dna_50M`.
- Parameters: leaf=32768, grain=16384, task_cutoff=262144, blocks_per_thread=8.
- 1 warmup discarded + 5 timed runs per config; report median, min, max.
- Affinity: `taskset -c PIN_CPU` (default `PIN_CPU=0`) pins the process to one
  logical CPU so it cannot migrate. `OMP_PROC_BIND=close`/`OMP_PLACES=cores` stay
  exported for the OpenMP runs, but they do not affect the sequential `dc` path.
- Limitation (WSL2): `lscpu -e` exposes no MAXMHZ and `/sys/.../cpufreq` is absent,
  so the real P/E topology and per-core frequency are not observable. A P-core
  cannot be selected by frequency; the pin only removes migration variance.
- Config order alternates (ascending on odd reps, descending on even reps).
- CLEAN and PROFILE builds are interleaved per dataset and repetition. Running
  every clean rep first and every `-DPROFILE` rep afterwards measures the second
  phase on an already hot machine, which made the profile look 40-60 % more
  expensive; a direct same-state A/B puts the instrumentation at 2 %.
- Timings use `steady_clock` inside the program; load is excluded.
- Peak RSS from `/usr/bin/time -v`.

## Scripts

```bash
# Sequential profile campaign (CLEAN build for phases + PROFILE build for
# merge sub-phases, counters and per-level tree distribution)
bash profiling/run_seq_profile.sh
# -> profiling/results/seq_clean.csv
# -> profiling/results/seq_prof.csv
# -> profiling/results/seq_levels.csv
# then: python3 profiling/aggregate_seq.py  (tables + SVG figures + HTML)

# Clean timings (normal build): dc + par P=1,2,4,8,12 on 10M/50M
bash profiling/run_clean_timings.sh
# -> profiling/results/clean_timings_raw.csv

# Instrumented phases (-DPROFILE): dc + par P=1,12 on 10M/50M
bash profiling/run_profile_phases.sh
# -> profiling/results/profile_raw.csv
# -> profiling/results/profile_levels.csv

# Timer overhead (empty steady_clock call)
g++ -O2 -std=c++17 profiling/timer_overhead.cpp -o /tmp/timer_overhead
/tmp/timer_overhead 10000000
```

## Notes

- `merge_seq` does not compute a prefix sum (it interleaves with an incremental
  index); the prefix sum only exists in `merge_par` Stage 2.
- `perf` may not be available in this WSL image; see the report for the exact
  status.
