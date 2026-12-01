#!/usr/bin/env python3
"""Corrected SEQUENTIAL profile report: markdown tables + SVG charts + HTML.

Reads (produced by run_seq_profile.sh):
  profiling/results/seq_clean.csv   CLEAN build: unbiased phases (setup/build/
                                    finish/leaf/merge/root_merge) + wall + RSS.
  profiling/results/seq_prof.csv    PROFILE build: merge sub-phases + counters.
  profiling/results/seq_levels.csv  PROFILE build: per tree level.

Key rule: absolute phase times and percentages come from the CLEAN build. The
PROFILE build is used ONLY for merge sub-phases, counters and the per-level
distribution, because its t_leaf is inflated by the cmp_suf counter.

Writes:
  profiling/results/seq_report.md
  profiling/results/seq_report.html
  profiling/results/fig_*.svg
No third-party modules required.
"""
import csv
import html
import os
import statistics as st

RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")

COLORS = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#9c755f"]


# --------------------------------------------------------------------------- io
def load(name):
    path = os.path.join(RES, name)
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    return [r for r in rows if r.get("rep", "0") not in ("0", "")]


def med(rows, key):
    vals = []
    for r in rows:
        v = r.get(key)
        if v is None or v == "":
            continue
        try:
            vals.append(float(v))
        except ValueError:
            pass
    return st.median(vals) if vals else None


def dataset_n(name):
    try:
        if name.endswith("M"):
            return float(name[:-1]) * 1_000_000.0
        if name.endswith("K"):
            return float(name[:-1]) * 1_000.0
        return float(name)
    except ValueError:
        return None


def fmt(x, nd=3):
    if x is None:
        return "n/a"
    if x != 0 and (abs(x) >= 1e5 or abs(x) < 1e-3):
        return f"{x:.{nd}e}"
    return f"{x:.{nd}f}"


def pct(a, b):
    if a is None or not b:
        return None
    return 100.0 * a / b


def fi(x):
    """Integer with thousands separators (counts, spans, bytes)."""
    if x is None:
        return "n/a"
    return f"{int(round(x)):,}"


def spread(rows, key):
    """(min, max, (max-min)/median*100) for a column."""
    vals = []
    for r in rows:
        v = r.get(key)
        if v in (None, ""):
            continue
        try:
            vals.append(float(v))
        except ValueError:
            pass
    if not vals:
        return None, None, None
    lo, hi = min(vals), max(vals)
    m = st.median(vals)
    return lo, hi, (100.0 * (hi - lo) / m if m else None)


# ------------------------------------------------------------------------- svg
def _esc(s):
    return html.escape(str(s))


def _svg_open(w, h):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="12">')


def _axes(plot, ymax, ylabel, unit, grid=5):
    x0, y0, x1, y1 = plot
    out = []
    for i in range(grid + 1):
        y = y1 - (y1 - y0) * i / grid
        val = ymax * i / grid
        out.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#e6e6e6"/>')
        out.append(f'<text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" fill="#555">{fmt(val, 2)}</text>')
    out.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="#888"/>')
    out.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#888"/>')
    out.append(f'<text x="{(x0+x1)/2:.0f}" y="{y1+40}" text-anchor="middle" fill="#333">{_esc(unit)}</text>')
    out.append(f'<text x="18" y="{(y0+y1)/2:.0f}" text-anchor="middle" fill="#333" '
               f'transform="rotate(-90 18 {(y0+y1)/2:.0f})">{_esc(ylabel)}</text>')
    return out


def _legend(x, y, names):
    out = []
    for i, nm in enumerate(names):
        yy = y + i * 18
        out.append(f'<rect x="{x}" y="{yy-9}" width="12" height="12" fill="{COLORS[i%len(COLORS)]}"/>')
        out.append(f'<text x="{x+18}" y="{yy+2}" fill="#333">{_esc(nm)}</text>')
    return out


def chart_stacked(title, cats, series, unit, ylabel, out_path):
    W, H = 780, 430
    x0, y0, x1, y1 = 75, 55, W - 175, H - 75
    totals = [sum(v[i] for _, v in series) for i in range(len(cats))]
    ymax = max(totals) if totals and max(totals) > 0 else 1.0
    bw = (x1 - x0) / len(cats) * 0.6
    parts = [_svg_open(W, H), f'<text x="{W/2}" y="26" text-anchor="middle" font-size="15" '
             f'font-weight="600" fill="#222">{_esc(title)}</text>']
    parts += _axes((x0, y0, x1, y1), ymax, ylabel, unit)
    for i, cat in enumerate(cats):
        cx = x0 + (x1 - x0) * (i + 0.5) / len(cats)
        base = y1
        for s, (name, vals) in enumerate(series):
            v = vals[i]
            h = (y1 - y0) * (v / ymax) if ymax else 0
            base -= h
            parts.append(f'<rect x="{cx-bw/2:.1f}" y="{base:.1f}" width="{bw:.1f}" height="{h:.1f}" '
                         f'fill="{COLORS[s%len(COLORS)]}"><title>{_esc(name)}: {fmt(v)}</title></rect>')
        parts.append(f'<text x="{cx:.0f}" y="{y1+20}" text-anchor="middle" fill="#333">{_esc(cat)}</text>')
    parts += _legend(x1 + 20, y0 + 12, [n for n, _ in series])
    parts.append("</svg>")
    _write(out_path, "\n".join(parts))


def chart_grouped(title, cats, series, unit, ylabel, out_path):
    W, H = 780, 430
    x0, y0, x1, y1 = 75, 55, W - 175, H - 75
    ymax = max((max(v) for _, v in series if v), default=0) or 1.0
    group = (x1 - x0) / len(cats)
    bw = group * 0.8 / len(series)
    parts = [_svg_open(W, H), f'<text x="{W/2}" y="26" text-anchor="middle" font-size="15" '
             f'font-weight="600" fill="#222">{_esc(title)}</text>']
    parts += _axes((x0, y0, x1, y1), ymax, ylabel, unit)
    for i, cat in enumerate(cats):
        gx = x0 + group * i + group * 0.1
        for s, (name, vals) in enumerate(series):
            v = vals[i]
            h = (y1 - y0) * (v / ymax) if ymax else 0
            parts.append(f'<rect x="{gx+s*bw:.1f}" y="{y1-h:.1f}" width="{bw*0.92:.1f}" height="{h:.1f}" '
                         f'fill="{COLORS[s%len(COLORS)]}"><title>{_esc(name)}: {fmt(v)}</title></rect>')
        parts.append(f'<text x="{gx+group*0.4:.0f}" y="{y1+20}" text-anchor="middle" fill="#333">{_esc(cat)}</text>')
    parts += _legend(x1 + 20, y0 + 12, [n for n, _ in series])
    parts.append("</svg>")
    _write(out_path, "\n".join(parts))


def chart_line(title, xs, series, unit, ylabel, out_path, xfmt=lambda v: fmt(v, 0)):
    W, H = 780, 430
    x0, y0, x1, y1 = 80, 55, W - 175, H - 75
    xmin, xmax = min(xs), max(xs)
    ymax = max((max(v) for _, v in series if v), default=0) or 1.0

    def px(x):
        return x0 + (x1 - x0) * (x - xmin) / (xmax - xmin) if xmax > xmin else (x0 + x1) / 2

    def py(y):
        return y1 - (y1 - y0) * (y / ymax)

    parts = [_svg_open(W, H), f'<text x="{W/2}" y="26" text-anchor="middle" font-size="15" '
             f'font-weight="600" fill="#222">{_esc(title)}</text>']
    parts += _axes((x0, y0, x1, y1), ymax, ylabel, unit)
    for x in xs:
        parts.append(f'<text x="{px(x):.0f}" y="{y1+20}" text-anchor="middle" fill="#333">{_esc(xfmt(x))}</text>')
    for s, (name, vals) in enumerate(series):
        pts = " ".join(f"{px(x):.1f},{py(v):.1f}" for x, v in zip(xs, vals))
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{COLORS[s%len(COLORS)]}" stroke-width="2.2"/>')
        for x, v in zip(xs, vals):
            parts.append(f'<circle cx="{px(x):.1f}" cy="{py(v):.1f}" r="3.5" fill="{COLORS[s%len(COLORS)]}">'
                         f'<title>{_esc(name)}: {fmt(v)}</title></circle>')
    parts += _legend(x1 + 20, y0 + 12, [n for n, _ in series])
    parts.append("</svg>")
    _write(out_path, "\n".join(parts))


def _write(name, text):
    os.makedirs(RES, exist_ok=True)
    with open(os.path.join(RES, name), "w", encoding="utf-8") as f:
        f.write(text)


# ---------------------------------------------------------------------- report
def main():
    clean = load("seq_clean.csv")
    prof = load("seq_prof.csv")
    levels = load("seq_levels.csv")

    clean_ds = sorted({r["dataset"] for r in clean}, key=lambda d: dataset_n(d) or 0)
    prof_ds = sorted({r["dataset"] for r in prof}, key=lambda d: dataset_n(d) or 0)

    md = ["# Perfil del programa secuencial (BWT divide y venceras)", ""]
    md.append("Tiempos en segundos (s), memoria en MiB (1 MiB = 1024 KiB). "
              "Mediana de 5 corridas (build limpio) y 3 (build -DPROFILE). "
              "Fases absolutas: build limpio (sin sesgo). Sub-fases y contadores: build -DPROFILE.")
    md.append("")

    # T1 phases (clean)
    if clean:
        md.append("## 1. Desglose de fases (build limpio, sin sesgo)")
        md.append("")
        md.append("| dataset | total (s) | setup (s) | hojas (s) | merge (s) | finish (s) | % setup | % hojas | % merge | % finish | RSS (MiB) |")
        md.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        ph = {}
        for ds in clean_ds:
            rows = [r for r in clean if r["dataset"] == ds]
            tot = med(rows, "seconds")
            se = med(rows, "setup")
            le = med(rows, "leaf")
            me = med(rows, "merge")
            fi_ = med(rows, "finish")
            rss = med(rows, "maxrss_kb")
            rss_mib = rss / 1024.0 if rss else None
            ph[ds] = dict(total=tot, setup=se, leaf=le, merge=me, finish=fi_, rss=rss_mib)
            md.append(f"| {ds} | {fmt(tot)} | {fmt(se)} | {fmt(le)} | {fmt(me)} | {fmt(fi_)} | "
                      f"{fmt(pct(se,tot),2)} | {fmt(pct(le,tot),2)} | {fmt(pct(me,tot),2)} | "
                      f"{fmt(pct(fi_,tot),2)} | {fmt(rss_mib,1)} |")
        md.append("")
        md.append("Dispersion del total por dataset (5 corridas cronometradas, proceso fijado con `taskset`):")
        md.append("")
        md.append("| dataset | min (s) | mediana (s) | max (s) | dispersion (max-min)/mediana |")
        md.append("|---|---:|---:|---:|---:|")
        for ds in clean_ds:
            rows = [r for r in clean if r["dataset"] == ds]
            lo, hi, sp = spread(rows, "seconds")
            md.append(f"| {ds} | {fmt(lo)} | {fmt(med(rows,'seconds'))} | {fmt(hi)} | {fmt(sp,2)} % |")
        md.append("")
        # consistency
        md.append("Chequeo de consistencia (build limpio):")
        md.append("")
        md.append("| dataset | setup+hojas+merge+finish | total | diff | hojas+merge | build | diff |")
        md.append("|---|---:|---:|---:|---:|---:|---:|")
        for ds in clean_ds:
            rows = [r for r in clean if r["dataset"] == ds]
            b = med(rows, "build")
            se, le, me, fn = med(rows, "setup"), med(rows, "leaf"), med(rows, "merge"), med(rows, "finish")
            tot = med(rows, "seconds")
            s1 = None if None in (se, le, me, fn) else se + le + me + fn
            s2 = None if None in (le, me) else le + me
            md.append(f"| {ds} | {fmt(s1)} | {fmt(tot)} | {fmt(None if None in (s1,tot) else s1-tot)} | "
                      f"{fmt(s2)} | {fmt(b)} | {fmt(None if None in (s2,b) else s2-b)} |")
        md.append("")

        # charts
        cats = clean_ds
        chart_stacked("Fases del programa secuencial (build limpio)", cats,
                      [("setup", [ph[d]["setup"] or 0 for d in cats]),
                       ("hojas", [ph[d]["leaf"] or 0 for d in cats]),
                       ("merge", [ph[d]["merge"] or 0 for d in cats]),
                       ("finish", [ph[d]["finish"] or 0 for d in cats])],
                      "tiempo (s)", "tiempo (s)", "fig_phases_stacked.svg")
        xs = [dataset_n(d) for d in cats]
        chart_line("Escalado del tiempo por fase", xs,
                   [("total", [ph[d]["total"] or 0 for d in cats]),
                    ("hojas", [ph[d]["leaf"] or 0 for d in cats]),
                    ("merge", [ph[d]["merge"] or 0 for d in cats])],
                   "n (bytes)", "tiempo (s)", "fig_scaling_lines.svg",
                   xfmt=lambda v: f"{v/1e6:.0f}M")
        chart_line("Costo por caracter (ns/char)", xs,
                   [("total", [(ph[d]["total"] or 0) * 1e9 / dataset_n(d) for d in cats]),
                    ("hojas", [(ph[d]["leaf"] or 0) * 1e9 / dataset_n(d) for d in cats]),
                    ("merge", [(ph[d]["merge"] or 0) * 1e9 / dataset_n(d) for d in cats])],
                   "n (bytes)", "ns / caracter", "fig_perchar_lines.svg",
                   xfmt=lambda v: f"{v/1e6:.0f}M")
        md.append("![fases](fig_phases_stacked.svg)")
        md.append("")
        md.append("![escalado](fig_scaling_lines.svg)")
        md.append("")
        md.append("![costo por caracter](fig_perchar_lines.svg)")
        md.append("")

    # T2 merge sub-phases (profile)
    if prof:
        md.append("## 2. Sub-fases del merge (build -DPROFILE)")
        md.append("")
        md.append("Porcentajes sobre el tiempo de merge del propio build -DPROFILE (consistente internamente).")
        md.append("")
        md.append("| dataset | gap setup (s) | busqueda binaria (s) | extension Ec.3 (s) | escritura (s) | % gap | % bin | % ext | % esc |")
        md.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        sub = {}
        for ds in prof_ds:
            rows = [r for r in prof if r["dataset"] == ds]
            gs, gb, ge, gw = (med(rows, k) for k in ("gap_setup", "gap_binsearch", "gap_extend", "gap_write"))
            me = med(rows, "merge")
            sub[ds] = dict(gs=gs, gb=gb, ge=ge, gw=gw, merge=me)
            md.append(f"| {ds} | {fmt(gs)} | {fmt(gb)} | {fmt(ge)} | {fmt(gw)} | "
                      f"{fmt(pct(gs,me),2)} | {fmt(pct(gb,me),2)} | {fmt(pct(ge,me),2)} | {fmt(pct(gw,me),2)} |")
        md.append("")
        chart_grouped("Sub-fases del merge (build -DPROFILE)", prof_ds,
                      [("gap setup", [sub[d]["gs"] or 0 for d in prof_ds]),
                       ("binsearch", [sub[d]["gb"] or 0 for d in prof_ds]),
                       ("extension Ec.3", [sub[d]["ge"] or 0 for d in prof_ds]),
                       ("escritura", [sub[d]["gw"] or 0 for d in prof_ds])],
                      "tiempo (s)", "tiempo (s)", "fig_merge_sub.svg")
        md.append("![sub-fases merge](fig_merge_sub.svg)")
        md.append("")

        # T3 counts
        md.append("## 3. Contadores (build -DPROFILE)")
        md.append("")
        md.append("| dataset | hojas | merges | cmp llamadas | cmp chars | media chars/cmp | max chars/cmp | bterm eval | bterm true | % bterm true |")
        md.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        cnt = {}
        for ds in prof_ds:
            rows = [r for r in prof if r["dataset"] == ds]
            nl = med(rows, "n_leaves"); nm = med(rows, "n_merges")
            cc = med(rows, "cmp_calls"); ch = med(rows, "cmp_chars")
            mx = med(rows, "cmp_max_chars"); be = med(rows, "bterm_evals"); bt = med(rows, "bterm_true")
            avg = (ch / cc) if (cc and ch) else None
            cnt[ds] = dict(nl=nl, nm=nm, cc=cc, ch=ch, avg=avg, mx=mx, be=be, bt=bt)
            md.append(f"| {ds} | {fi(nl)} | {fi(nm)} | {fi(cc)} | {fi(ch)} | {fmt(avg,2)} | "
                      f"{fi(mx)} | {fi(be)} | {fi(bt)} | {fmt(pct(bt,be),3)} |")
        md.append("")
        md.append("Chequeo: hojas - 1 == merges?  " +
                  "; ".join(f"{ds}: {'OK' if (cnt[ds]['nl'] is not None and cnt[ds]['nm'] is not None and cnt[ds]['nl']-1==cnt[ds]['nm']) else 'NO'}" for ds in prof_ds))
        md.append("")
        xs2 = [dataset_n(d) for d in prof_ds]
        chart_line("Comparaciones de sufijos (chars) vs n", xs2,
                   [("cmp chars", [cnt[d]["ch"] or 0 for d in prof_ds])],
                   "n (bytes)", "chars comparados", "fig_cmp_line.svg",
                   xfmt=lambda v: f"{v/1e6:.0f}M")
        md.append("![comparaciones](fig_cmp_line.svg)")
        md.append("")

    # T4 levels (profile)
    if levels:
        md.append("## 4. Distribucion por nivel del arbol (build -DPROFILE)")
        md.append("")
        for ds in prof_ds:
            rows = [r for r in levels if r["dataset"] == ds]
            if not rows:
                continue
            md.append(f"### {ds}")
            md.append("")
            md.append("| nivel | merges | span medio (chars) | chars | tiempo (s) | % del merge |")
            md.append("|---:|---:|---:|---:|---:|---:|")
            lv = {}
            for r in rows:
                lv.setdefault(int(float(r["level"])), []).append(r)
            for level in sorted(lv):
                rr = lv[level]
                md.append(f"| {level} | {fi(med(rr,'merges'))} | {fi(med(rr,'avg_span'))} | "
                          f"{fi(med(rr,'chars'))} | {fmt(med(rr,'time'))} | {fmt(med(rr,'pct'),2)} |")
            md.append("")
            lvl_list = sorted(lv)
            chart_grouped(f"Tiempo de merge por nivel ({ds})", [str(l) for l in lvl_list],
                          [(ds, [med(lv[l], 'time') or 0 for l in lvl_list])],
                          "nivel del arbol", "tiempo (s)", f"fig_levels_{ds}.svg")
            md.append(f"![niveles {ds}](fig_levels_{ds}.svg)")
            md.append("")

    # T5 scaling summary
    if clean:
        md.append("## 5. Escalado (build limpio)")
        md.append("")
        md.append("| dataset | n (bytes) | total (s) | total (ns/char) | hojas (ns/char) | merge (ns/char) |")
        md.append("|---|---:|---:|---:|---:|---:|")
        for ds in clean_ds:
            n = dataset_n(ds)
            p = ph[ds]
            md.append(f"| {ds} | {fi(n)} | {fmt(p['total'])} | "
                      f"{fmt((p['total'] or 0)*1e9/n if n else None,3)} | "
                      f"{fmt((p['leaf'] or 0)*1e9/n if n else None,3)} | "
                      f"{fmt((p['merge'] or 0)*1e9/n if n else None,3)} |")
        md.append("")

    text = "\n".join(md) + "\n"
    _write("seq_report.md", text)

    # HTML with inline SVG
    body = ["<!doctype html><html><head><meta charset='utf-8'><title>Perfil secuencial BWT</title>",
            "<style>body{font-family:Segoe UI,Arial,sans-serif;max-width:900px;margin:24px auto;color:#222}"
            "table{border-collapse:collapse;margin:12px 0}td,th{border:1px solid #ccc;padding:4px 8px;font-size:13px}"
            "th{background:#f2f2f2}img{max-width:100%;margin:10px 0;border:1px solid #eee}h2{margin-top:28px}"
            "code{background:#f4f4f4;padding:1px 4px}</style></head><body>"]
    body.append("<h1>Perfil del programa secuencial (BWT divide y venceras)</h1>")
    # reuse markdown body but replace image links with inline svg
    import re
    for line in md:
        if line.startswith("!["):
            m = re.search(r"\((.*?)\)", line)
            if m and os.path.exists(os.path.join(RES, m.group(1))):
                with open(os.path.join(RES, m.group(1)), encoding="utf-8") as f:
                    body.append(f.read())
            continue
        if line.startswith("# "):
            body.append(f"<h1>{_esc(line[2:])}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{_esc(line[3:])}</h2>")
        elif line.startswith("### "):
            body.append(f"<h3>{_esc(line[4:])}</h3>")
        elif line.startswith("|"):
            body.append(line)
        elif line.strip() == "":
            body.append("")
        else:
            body.append(f"<p>{_esc(line)}</p>")
    # convert simple markdown tables to html tables
    html_body = _md_tables_to_html("\n".join(body))
    _write("seq_report.html", html_body + "</body></html>")

    # console summary
    print(text)
    print("wrote seq_report.md, seq_report.html and fig_*.svg in", RES)


def _md_tables_to_html(text):
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        if lines[i].startswith("|") and i + 1 < len(lines) and set(lines[i+1].replace("|", "").replace(":", "").replace("-", "").strip()) == set():
            header = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            out.append("<table><tr>" + "".join(f"<th>{_esc(h)}</th>" for h in header) + "</tr>")
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in cells) + "</tr>")
                i += 1
            out.append("</table>")
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out)


if __name__ == "__main__":
    main()
