#!/usr/bin/env python3
"""Aggregate the profiling CSVs into markdown tables. Deterministic; no estimates.

Reads (all optional, missing files are reported):
  profiling/results/clean_timings_raw.csv
  profiling/results/profile_raw.csv
  profiling/results/profile_levels.csv
  profiling/results/timer_overhead.txt

Writes:
  profiling/results/summary.md
  profiling/results/summary.json
"""
import csv
import json
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")


def read_csv(name):
    path = os.path.join(RES, name)
    if not os.path.exists(path):
        return None
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def med(rows, key):
    vals = [fnum(r[key]) for r in rows]
    vals = [v for v in vals if v is not None]
    return st.median(vals) if vals else None


def mn(rows, key):
    vals = [fnum(r[key]) for r in rows if fnum(r[key]) is not None]
    return min(vals) if vals else None


def mx(rows, key):
    vals = [fnum(r[key]) for r in rows if fnum(r[key]) is not None]
    return max(vals) if vals else None


def fmt(x, nd=6):
    return "n/a" if x is None else f"{x:.{nd}f}"


def pct(x, total):
    if x is None or total in (None, 0):
        return None
    return 100.0 * x / total


def group(rows, keys):
    out = {}
    for r in rows:
        k = tuple(r[key] for key in keys)
        out.setdefault(k, []).append(r)
    return out


def main():
    clean = read_csv("clean_timings_raw.csv")
    prof = read_csv("profile_raw.csv")
    levels = read_csv("profile_levels.csv")

    md = []
    meta = {}

    md.append("# BWT D&C profiling — measured data\n")
    md.append("All values are measured; nothing is estimated. Times in seconds (s), "
              "percentages in %, memory in MiB (1 MiB = 1024 KiB).\n")

    # ---------------------------------------------------------------- Table 4
    if clean:
        md.append("## 1. Wall-clock times (normal build, no -DPROFILE)\n")
        md.append("Protocol: 1 warmup discarded + 5 runs; median, min, max; "
                  "OMP_PROC_BIND=close, OMP_PLACES=cores; peak RSS from `/usr/bin/time -v`.\n")
        md.append("| dataset | algo | P | median (s) | min (s) | max (s) | RSS median (MiB) | RSS max (MiB) |")
        md.append("|---|---|---:|---:|---:|---:|---:|---:|")
        g = group(clean, ["dataset", "algo", "P"])
        summary = {}
        for (ds, algo, P), rows in sorted(g.items(), key=lambda kv: (kv[0][0], kv[0][1], int(kv[0][2]))):
            secs = [fnum(r["seconds"]) for r in rows if fnum(r["seconds"]) is not None]
            rss = [fnum(r["maxrss_kb"]) for r in rows if fnum(r["maxrss_kb"]) is not None]
            rss_mib = [x / 1024.0 for x in rss]
            summary[f"{ds}|{algo}|{P}"] = {
                "n": len(secs),
                "median_s": st.median(secs) if secs else None,
                "min_s": min(secs) if secs else None,
                "max_s": max(secs) if secs else None,
                "rss_median_mib": st.median(rss_mib) if rss_mib else None,
                "rss_max_mib": max(rss_mib) if rss_mib else None,
            }
            md.append(f"| {ds} | {algo} | {P} | {fmt(st.median(secs) if secs else None)} | "
                      f"{fmt(min(secs) if secs else None)} | {fmt(max(secs) if secs else None)} | "
                      f"{fmt(st.median(rss_mib) if rss_mib else None, 1)} | "
                      f"{fmt(max(rss_mib) if rss_mib else None, 1)} |")
        md.append("")
        meta["clean"] = summary

    # ------------------------------------------------------- Sequential phases
    if prof:
        md.append("## 2. Sequential phases (dc, -DPROFILE build)\n")
        md.append("Medians over 5 runs. `merge_seq` does **not** compute a prefix sum "
                  "(it interleaves with an incremental index), so that row is *no aplica*.\n")
        dc = [r for r in prof if r["algo"] == "dc"]
        gdc = group(dc, ["dataset"])
        datasets = sorted(gdc.keys())
        # header
        head = "| phase | " + " | ".join(f"{d[0]} s | {d[0]} % total" for d in datasets) + " |"
        sep = "|---|" + "---:|---:|" * len(datasets)
        md.append(head)
        md.append(sep)
        seq = {}
        for d in datasets:
            rows = gdc[d]
            total = med(rows, "total")
            setup = med(rows, "setup")
            build = med(rows, "build")
            finish = med(rows, "finish")
            leaf = med(rows, "leaf")
            merge = med(rows, "merge")
            gs = med(rows, "gap_setup")
            gb = med(rows, "gap_binsearch")
            ge = med(rows, "gap_extend")
            gw = med(rows, "gap_write")
            phases = {
                "Preparación (encode/reserva)": setup,
                "Hojas (ordenar + BWT)": leaf,
                "Fusión total": merge,
                "  · gap setup (occ+C_L+inv+zero)": gs,
                "  · búsqueda binaria inicial": gb,
                "  · extensión Ec.3": ge,
                "  · escritura (interleave)": gw,
                "Finalización": finish,
                "Total (wall, algoritmo)": total,
            }
            seq[d[0]] = {k: v for k, v in phases.items()}
            seq[d[0]]["sum_phases"] = None if None in (setup, build, finish) else setup + build + finish
            seq[d[0]]["diff_sum_total"] = (None if (setup is None or build is None or finish is None or total is None)
                                           else (setup + build + finish) - total)
            seq[d[0]]["build"] = build
            seq[d[0]]["leaf_plus_merge"] = None if None in (leaf, merge) else leaf + merge
            seq[d[0]]["diff_build"] = (None if (leaf is None or merge is None or build is None)
                                       else (leaf + merge) - build)
            seq[d[0]]["merge_parts"] = None if None in (gs, gb, ge, gw) else gs + gb + ge + gw
            seq[d[0]]["diff_merge"] = (None if (gs is None or gb is None or ge is None or gw is None or merge is None)
                                       else (gs + gb + ge + gw) - merge)
        for name in ["Preparación (encode/reserva)", "Hojas (ordenar + BWT)", "Fusión total",
                     "  · gap setup (occ+C_L+inv+zero)", "  · búsqueda binaria inicial",
                     "  · extensión Ec.3", "  · escritura (interleave)", "Finalización",
                     "Total (wall, algoritmo)"]:
            cells = []
            for d in datasets:
                v = seq[d[0]][name]
                total = seq[d[0]]["Total (wall, algoritmo)"]
                cells.append(fmt(v))
                cells.append(fmt(pct(v, total), 2))
            md.append(f"| {name} | " + " | ".join(cells) + " |")
        md.append("")
        md.append("Sum checks (s):\n")
        md.append("| dataset | setup+build+finish | total | diff | leaf+merge | build | diff | "
                  "gap_parts | merge | diff |")
        md.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for d in datasets:
            s = seq[d[0]]
            md.append(f"| {d[0]} | {fmt(s['sum_phases'])} | {fmt(s['Total (wall, algoritmo)'])} | "
                      f"{fmt(s['diff_sum_total'])} | {fmt(s['leaf_plus_merge'])} | {fmt(s['build'])} | "
                      f"{fmt(s['diff_build'])} | {fmt(s['merge_parts'])} | {fmt(s['Fusión total'])} | "
                      f"{fmt(s['diff_merge'])} |")
        md.append("")
        md.append("Within-merge share (% of merge time):\n")
        md.append("| dataset | gap setup | binsearch | ext Ec.3 | write |")
        md.append("|---|---:|---:|---:|---:|")
        for d in datasets:
            s = seq[d[0]]
            m = s["Fusión total"]
            md.append(f"| {d[0]} | {fmt(pct(s['  · gap setup (occ+C_L+inv+zero)'], m), 2)} | "
                      f"{fmt(pct(s['  · búsqueda binaria inicial'], m), 2)} | "
                      f"{fmt(pct(s['  · extensión Ec.3'], m), 2)} | "
                      f"{fmt(pct(s['  · escritura (interleave)'], m), 2)} |")
        md.append("")
        meta["sequential"] = seq

        # ------------------------------------------------- Merge frequency
        md.append("## 3. Merge frequency (dc, -DPROFILE build)\n")
        md.append("| dataset | leaves | merges | leaves-1 | match | merges > task_cutoff | merges <= task_cutoff |")
        md.append("|---|---:|---:|---:|:---:|---:|---:|")
        freq = {}
        for d in datasets:
            rows = gdc[d]
            leaves = med(rows, "n_leaves")
            merges = med(rows, "n_merges")
            gt = med(rows, "merges_gt_cutoff")
            le = med(rows, "merges_le_cutoff")
            freq[d[0]] = {"leaves": leaves, "merges": merges, "gt": gt, "le": le}
            md.append(f"| {d[0]} | {fmt(leaves, 0)} | {fmt(merges, 0)} | "
                      f"{fmt(None if leaves is None else leaves - 1, 0)} | "
                      f"{'yes' if (leaves is not None and merges is not None and leaves - 1 == merges) else 'NO'} | "
                      f"{fmt(gt, 0)} | {fmt(le, 0)} |")
        md.append("")
        if levels:
            md.append("Per tree level (root = 0), dc, medians over 5 runs:\n")
            gl = group(levels, ["dataset", "level"])
            lv = {}
            for d in datasets:
                md.append(f"### {d[0]}\n")
                md.append("| level | merges | avg chunk (chars) | chars processed | time (s) | % of merge time |")
                md.append("|---:|---:|---:|---:|---:|---:|")
                for (ds, level), rows in sorted(gl.items(), key=lambda kv: (kv[0][0], int(kv[0][1]))):
                    if ds != d[0]:
                        continue
                    merges = med(rows, "merges")
                    avg = med(rows, "avg_span")
                    chars = med(rows, "chars")
                    t = med(rows, "time")
                    pc = med(rows, "pct")
                    lv.setdefault(d[0], []).append({"level": int(level), "merges": merges,
                                                    "avg_span": avg, "chars": chars,
                                                    "time": t, "pct": pc})
                    md.append(f"| {level} | {fmt(merges, 0)} | {fmt(avg, 1)} | {fmt(chars, 0)} | "
                              f"{fmt(t)} | {fmt(pc, 2)} |")
                md.append("")
            meta["levels"] = lv
        md.append("Suffix comparisons (`cmp_suf`, dc) and term b:\n")
        md.append("| dataset | cmp calls | chars compared | avg chars/cmp | max chars/cmp | "
                  "bterm evals | bterm true | bterm true % |")
        md.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        cmpinfo = {}
        for d in datasets:
            rows = gdc[d]
            calls = med(rows, "cmp_calls")
            chars = med(rows, "cmp_chars")
            cmax = med(rows, "cmp_max_chars")
            ev = med(rows, "bterm_evals")
            tv = med(rows, "bterm_true")
            avg = (chars / calls) if (calls not in (None, 0)) else None
            tp = pct(tv, ev)
            cmpinfo[d[0]] = {"calls": calls, "chars": chars, "avg": avg, "max": cmax,
                             "bterm_evals": ev, "bterm_true": tv, "bterm_true_pct": tp}
            md.append(f"| {d[0]} | {fmt(calls, 0)} | {fmt(chars, 0)} | {fmt(avg, 3)} | {fmt(cmax, 0)} | "
                      f"{fmt(ev, 0)} | {fmt(tv, 0)} | {fmt(tp, 3)} |")
        md.append("")
        meta["freq"] = freq
        meta["cmp"] = cmpinfo

        # ------------------------------------------------------- Amdahl
        md.append("## 4. Amdahl (par, -DPROFILE build for phases; clean build for S(P))\n")
        par = [r for r in prof if r["algo"] == "par"]
        gp = group(par, ["dataset", "P"])
        md.append("Sequential components in par, medians over 5 runs, and % over T_dc "
                  "(T_dc = median dc total from the -DPROFILE build):\n")
        md.append("| dataset | P | prep (s) | Etapa 2 prefix (s) | finalización (s) | "
                  "prep % T_dc | prefix % T_dc | finish % T_dc | f = (prep+prefix+finish)/T_dc |")
        md.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        amdahl = {}
        for d in datasets:
            tdc = seq[d[0]]["Total (wall, algoritmo)"]
            for P in ["1", "12"]:
                rows = gp.get((d[0], P))
                if not rows:
                    continue
                prep = med(rows, "setup")
                prefix = med(rows, "par_prefix")
                fin = med(rows, "finish")
                f = None
                if None not in (prep, prefix, fin, tdc) and tdc:
                    f = (prep + prefix + fin) / tdc
                amdahl[f"{d[0]}|{P}"] = {"prep": prep, "prefix": prefix, "finish": fin,
                                         "tdc_prof": tdc, "f": f}
                md.append(f"| {d[0]} | {P} | {fmt(prep)} | {fmt(prefix)} | {fmt(fin)} | "
                          f"{fmt(pct(prep, tdc), 3)} | {fmt(pct(prefix, tdc), 3)} | "
                          f"{fmt(pct(fin, tdc), 3)} | {fmt(f)} |")
        md.append("")
        md.append("Observed speedup and Karp-Flatt from the clean build:\n")
        md.append("| dataset | P | T_dc (s) | T_par(P) (s) | S(P)=T_dc/T_par | e(P)=(1/S-1/P)/(1-1/P) |")
        md.append("|---|---:|---:|---:|---:|---:|")
        speed = {}
        for d in datasets:
            base = meta.get("clean", {}).get(f"{d[0]}|dc|0", {})
            tdc = base.get("median_s")
            for P in ["1", "2", "4", "8", "12"]:
                cell = meta.get("clean", {}).get(f"{d[0]}|par|{P}", {})
                tpar = cell.get("median_s")
                S = (tdc / tpar) if (tdc and tpar) else None
                p = int(P)
                if p == 1 or S is None:
                    e = None
                else:
                    e = (1.0 / S - 1.0 / p) / (1.0 - 1.0 / p)
                speed[f"{d[0]}|{P}"] = {"tdc": tdc, "tpar": tpar, "S": S, "e": e}
                md.append(f"| {d[0]} | {P} | {fmt(tdc)} | {fmt(tpar)} | {fmt(S, 4)} | {fmt(e, 4)} |")
        md.append("")
        meta["amdahl"] = amdahl
        meta["speed"] = speed

    # ------------------------------------------------------------ timer overhead
    to_path = os.path.join(RES, "timer_overhead.txt")
    if os.path.exists(to_path):
        md.append("## 5. Timer overhead (steady_clock)\n")
        with open(to_path) as f:
            md.append("```\n" + f.read().strip() + "\n```\n")

    # ---------------------------------------------------------------- anomalies
    md.append("## 6. Anomalies\n")
    anomalies = []
    if clean:
        for (ds, algo, P), rows in group(clean, ["dataset", "algo", "P"]).items():
            secs = [fnum(r["seconds"]) for r in rows if fnum(r["seconds"]) is not None]
            if len(secs) >= 2:
                m = st.median(secs)
                spread = (max(secs) - min(secs)) / m if m else 0
                if spread > 0.10:
                    anomalies.append(f"{ds} {algo} P={P}: (max-min)/median = {spread*100:.1f}% > 10% "
                                     f"(min={min(secs):.6f}, med={m:.6f}, max={max(secs):.6f})")
    if prof:
        for d in datasets:
            s = seq[d[0]]
            if s["diff_sum_total"] is not None and s["Total (wall, algoritmo)"]:
                rel = abs(s["diff_sum_total"]) / s["Total (wall, algoritmo)"] * 100
                if rel > 1.0:
                    anomalies.append(f"{d[0]} dc: |setup+build+finish - total| = {rel:.2f}% > 1%")
            if s["diff_build"] is not None and s["build"]:
                rel = abs(s["diff_build"]) / s["build"] * 100
                if rel > 1.0:
                    anomalies.append(f"{d[0]} dc: |leaf+merge - build| = {rel:.2f}% > 1%")
            if s["diff_merge"] is not None and s["Fusión total"]:
                rel = abs(s["diff_merge"]) / s["Fusión total"] * 100
                if rel > 1.0:
                    anomalies.append(f"{d[0]} dc: |gap_parts - merge| = {rel:.2f}% > 1%")
            fr = freq[d[0]]
            if fr["leaves"] is not None and fr["merges"] is not None and fr["leaves"] - 1 != fr["merges"]:
                anomalies.append(f"{d[0]} dc: leaves-1 ({fr['leaves']-1}) != merges ({fr['merges']})")
    if not anomalies:
        md.append("No anomaly above the configured thresholds (>10% run spread; >1% phase-sum mismatch).")
    else:
        for a in anomalies:
            md.append(f"- {a}")
    md.append("")
    meta["anomalies"] = anomalies

    text = "\n".join(md) + "\n"
    os.makedirs(RES, exist_ok=True)
    with open(os.path.join(RES, "summary.md"), "w") as f:
        f.write(text)
    with open(os.path.join(RES, "summary.json"), "w") as f:
        json.dump(meta, f, indent=2)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
