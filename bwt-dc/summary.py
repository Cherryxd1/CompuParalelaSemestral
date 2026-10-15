#!/usr/bin/env python3
"""Summarize bench.sh CSV: median per (algo,threads) + speedup and efficiency.
Usage: ./bench.sh ... | python3 summary.py
Reference for speedup: median of par@1 (same code path). Also shows vs-dc.
"""
import csv
import statistics
import sys

rows = list(csv.DictReader(sys.stdin))
groups = {}
for r in rows:
    groups.setdefault((r["algo"], r["threads"]), []).append(float(r["seconds"]))

med = {k: statistics.median(v) for k, v in groups.items()}
n = rows[0]["n"] if rows else "?"
print(f"n={n} leaf={rows[0]['leaf']} grain={rows[0]['grain']} (medians over {len(next(iter(groups.values())))} reps)")
print("algo threads median_s speedup_vs_par1 speedup_vs_dc eff_vs_par1")
ref_par1 = med.get(("par", "1"))
ref_dc = med.get(("dc", "0"))
for (algo, th), reps in sorted(groups.items(), key=lambda kv: (kv[0][0], int(kv[0][1]))):
    medv = med[(algo, th)]
    s_par1 = (ref_par1 / medv) if ref_par1 else float("nan")
    s_dc = (ref_dc / medv) if ref_dc else float("nan")
    eff = s_par1 / int(th) if algo == "par" else float("nan")
    print(f"{algo} {th} {medv:.6f} {s_par1:.3f} {s_dc:.3f} {eff:.3f}")
