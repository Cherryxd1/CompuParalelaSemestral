# Benchmark guide (T4)

Build and check first (runs inside WSL, where g++ lives):

```bash
cd bwt-dc && make bwt && ./bwt check   # must end in ALL OK
```

## Real dataset: Pizza&Chili `dna`

1. Download `dna` from https://pizzachili.dcc.uchile.cl/ (plain text, ~50MB).
2. Put it at `bwt-dc/data/dna` (git-ignored, too big for the repo).
3. Full run (fixed leaf/grain for a fair speedup):

```bash
./bench.sh data/dna 0 32768 16384 5 | tee results_dna.csv
python3 summary.py < results_dna.csv
```

## Quick smoke run (no download, deterministic synthetic DNA)

```bash
P_LIST="1 2" ./bench.sh gen:200000:4 0 32768 16384 2 | tee smoke.csv
python3 summary.py < smoke.csv
```

## Method (locked for the paper)

- Timing excludes load/encode (measured only around the algorithm).
- 1 warmup per config (excluded), then REPS timed reps; report the median.
- `OMP_PROC_BIND=close`, thread counts from `P_LIST` (default `1 2 4 8 12`).
- Metrics: `S_p = T(par,1) / T(par,p)`, `E_p = S_p / p`; extra column vs `dc` (sequential path).
- Honesty note: on uniform random DNA most time is leaf sorting, so expect
  modest speedups; the paper's contribution (parallel merge) shows best on
  large real genomes where upper-level merges dominate.
