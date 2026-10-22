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

## Datasets (multi-size)

Generate size variants from the real DNA corpus:

```bash
./gen_datasets.sh data/dna   # creates data/dna_10M, data/dna_50M, data/dna_full
```

| Dataset | Size | RAM needed (WSL) | Use |
|---------|------|------------------|-----|
| `data/dna_10M`  | 10 MB  | any     | fast iteration, smoke tests |
| `data/dna_50M`  | 50 MB  | >= 8 GB | representative bench, default |
| `data/dna_full` | 385 MB | >= 12 GB| full run, uses all resources |

Run a specific size:

```bash
P_LIST="1 2 4 8 12" ./bench.sh data/dna_50M 0 32768 16384 3 | tee results_50M.csv
python3 summary.py < results_50M.csv
```

Note: the full dataset (385 MB) needs ~10 GB of RAM (O(n) ints in 4 arrays + gap + inv)
and WSL configured with `memory=12GB` in `.wslconfig`. The esqueleto didactico has no
sampled SA / wavelet matrix, so memory is O(n) words, not O(n log log n) bits.

- Timing excludes load/encode (measured only around the algorithm).
- 1 warmup per config (excluded), then REPS timed reps; report the median.
- `OMP_PROC_BIND=close`, thread counts from `P_LIST` (default `1 2 4 8 12`).
- Metrics: `S_p = T(par,1) / T(par,p)`, `E_p = S_p / p`; extra column vs `dc` (sequential path).
- Honesty note: on uniform random DNA most time is leaf sorting, so expect
  modest speedups; the paper's contribution (parallel merge) shows best on
  large real genomes where upper-level merges dominate.
