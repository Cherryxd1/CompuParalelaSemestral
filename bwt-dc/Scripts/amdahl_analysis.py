#!/usr/bin/env python3
"""Análisis de la Ley de Amdahl y de la ruta crítica para dc vs par.

Entradas (profiling/results/; las ausentes se omiten con aviso):
  seq_clean.csv     fases limpias del dc secuencial          (run_seq_profile.sh)
  seq_prof.csv      sub-fases y contadores (-DPROFILE)        (run_seq_profile.sh)
  seq_levels.csv    tiempo por nivel del árbol (-DPROFILE)    (run_seq_profile.sh)
  amdahl_runs.csv   dc / par P=1..12, mismo protocolo         (run_amdahl_campaign.sh)
  amdahl_prefix.csv par_prefix (Etapa 2 serial)               (run_amdahl_campaign.sh)
  capacity.csv      capacidad efectiva de la CPU              (run_capacity.sh)
  pin_ab.csv        A/B del pinning                           (run_pin_ab.sh)
  bench_merge.csv   (opcional) salida de ./bench_merge, para el speedup interno de
                    la fusión:  ./bench_merge -sizes 5000000 -threads 1,2,4,8,12 \
                                -reps 5 > profiling/results/bench_merge.csv

Modelos
  M1  Amdahl clásico:  S(P) = 1 / (f_s + (1-f_s)/P),  f_s = (setup+finish)/T_dc.
      Variante M1b: suma además la Etapa 2 serial (par_prefix) como trabajo serial
      añadido por la paralelización.
  M2  Ruta crítica del árbol. La fusión del nivel l (2^l fusiones simultáneas) solo
      escala con min(P, 2^l * s_in(P/2^l)); s_in es el speedup interno de una fusión.
      Con fusión serial (parsm) y P->inf:  T_inf = serial + leaf/n_leaves + sum_l t_l/2^l.
  Karp-Flatt  e(P) = (1/S - 1/P) / (1 - 1/P), con S = T_par(1)/T_par(P).
  Capacidad   P_eff = capacity(P) (curva medida) en lugar de P nominal.

Escribe: amdahl_report.md, amdahl_report.html, amdahl_*.csv y fig_amdahl_*.svg.
Solo biblioteca estándar.
"""
import csv
import html
import math
import os
import statistics as st

RES = os.environ.get("RESULTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "profiling", "results")
)
# Los .sh escriben en profiling/results/ (cd "$(dirname $0)/.."). Antes este módulo
# resolvía "results" junto a sí mismo, que no existe para Scripts/.
COLORS = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#9c755f"]
# Speedup interno de la fusión usado si no existe bench_merge.csv (Entrega 2, 1 corrida;
# el valor 2,3x con P=2 es superlineal y se trunca a P en el modelo).
DEFAULT_MERGE_SP = {2: 2.3, 4: 3.7, 8: 4.3, 12: 5.2}

NOTES, WARN = [], []


# --------------------------------------------------------------------------- io
def load(name, quiet=False):
    path = os.path.join(RES, name)
    if not os.path.exists(path):
        if not quiet:
            WARN.append(f"No existe {name}: se omiten las secciones que lo usan.")
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def col(rows, key, **flt):
    out = []
    for r in rows:
        if all(r.get(k) == str(v) for k, v in flt.items()):
            x = num(r.get(key))
            if x is not None:
                out.append(x)
    return out


def med(xs):
    return st.median(xs) if xs else None


def spread_pct(xs):
    m = med(xs)
    return 100.0 * (max(xs) - min(xs)) / m if xs and m else None


def f(x, nd=3):
    return "n/a" if x is None else f"{x:.{nd}f}"


def fi(x):
    return "n/a" if x is None else f"{int(round(x)):,}"


def dataset_n(name):
    try:
        return float(name[:-1]) * (1e6 if name.endswith("M") else 1e3 if name.endswith("K") else 1)
    except ValueError:
        return None


# ----------------------------------------------------------------------- modelos
def make_s_in(merge_sp):
    """Interpolación log-lineal del speedup interno de la fusión; s_in(q) <= q."""
    pts = {1: 1.0}
    for p, s in merge_sp.items():
        pts[p] = min(float(s), float(p))
    ks = sorted(pts)

    def s_in(q):
        if q <= 1:
            return 1.0
        if q >= ks[-1]:
            return pts[ks[-1]]
        for a, b in zip(ks, ks[1:]):
            if a <= q <= b:
                w = (math.log(q) - math.log(a)) / (math.log(b) - math.log(a))
                return pts[a] + w * (pts[b] - pts[a])
        return 1.0
    return s_in


def amdahl(fs, P):
    return 1.0 / (fs + (1.0 - fs) / P)


def predict_m2(d, P_eff, s_in, prefix=0.0, serial_merge=False):
    """Tiempo predicho (s). d: serial, leaf, n_leaves, lev (tiempos por nivel, s)."""
    t = d["serial"] + d["leaf"] / max(1.0, min(P_eff, d["n_leaves"]))
    for l, lt in enumerate(d["lev"]):
        m = 2 ** l
        if serial_merge:
            sp = min(P_eff, m)
        else:
            sp = P_eff if m >= P_eff else m * s_in(P_eff / m)
        t += lt / max(1.0, min(sp, P_eff))
    return t + prefix


def span_serial_merge(d):
    return d["serial"] + d["leaf"] / d["n_leaves"] + sum(lt / 2 ** l for l, lt in enumerate(d["lev"]))


def karp_flatt(S, P):
    return None if P <= 1 or not S else (1.0 / S - 1.0 / P) / (1.0 - 1.0 / P)


# ------------------------------------------------------------------------ figuras
def _svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="12">'
            f'<rect width="{w}" height="{h}" fill="white"/>{body}</svg>')


def chart_lines(title, xs, series, ylabel, out, ymax=None, diag=False):
    """series: [(nombre, [y|None...], estilo, (lo,hi)|None)], estilo: 'line'|'dash'|'pts'."""
    W, H, x0, y0, x1, y1 = 760, 440, 70, 50, 560, 360
    vals = [y for s in series for y in s[1] if y is not None]
    for s in series:
        if s[3]:
            vals += [v for v in s[3][0] + s[3][1] if v is not None]
    ymax = ymax or (max(vals) * 1.08 if vals else 1)
    if vals and max(vals) * 1.02 > ymax:   # un tope fijo (p.ej. eficiencia) no debe recortar puntos
        ymax = max(vals) * 1.08
    xl = list(xs)

    def px(i):
        return x0 + (x1 - x0) * (i + 0.5) / len(xl)

    def py(y):
        return y1 - (y1 - y0) * y / ymax
    b = [f'<text x="{(x0+x1)//2}" y="26" text-anchor="middle" font-size="15" font-weight="bold">{html.escape(title)}</text>']
    for k in range(6):
        y = y1 - (y1 - y0) * k / 5
        b.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#e6e6e6"/>'
                 f'<text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" fill="#555">{ymax*k/5:.1f}</text>')
    b.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="#888"/><line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#888"/>')
    for i, x in enumerate(xl):
        b.append(f'<text x="{px(i):.1f}" y="{y1+18}" text-anchor="middle" fill="#333">{x}</text>')
    b.append(f'<text x="{(x0+x1)//2}" y="{y1+40}" text-anchor="middle">P (hebras)</text>')
    b.append(f'<text x="18" y="{(y0+y1)//2}" text-anchor="middle" transform="rotate(-90 18 {(y0+y1)//2})">{html.escape(ylabel)}</text>')
    for si, (name, ys, style, rng) in enumerate(series):
        c = COLORS[si % len(COLORS)]
        pts = [(px(i), py(y)) for i, y in enumerate(ys) if y is not None]
        if style in ("line", "dash") and len(pts) > 1:
            dash = ' stroke-dasharray="6 4"' if style == "dash" else ""
            b.append(f'<polyline fill="none" stroke="{c}" stroke-width="2"{dash} points="' + " ".join(f"{a:.1f},{bb:.1f}" for a, bb in pts) + '"/>')
        for i, y in enumerate(ys):
            if y is None:
                continue
            b.append(f'<circle cx="{px(i):.1f}" cy="{py(y):.1f}" r="{4 if style=="pts" else 3}" fill="{c}"/>')
            if rng and rng[0][i] is not None:
                b.append(f'<line x1="{px(i):.1f}" y1="{py(rng[0][i]):.1f}" x2="{px(i):.1f}" y2="{py(rng[1][i]):.1f}" stroke="{c}" stroke-width="1.5"/>')
        ly = y0 + 18 * si
        b.append(f'<rect x="{x1+20}" y="{ly}" width="12" height="12" fill="{c}"/><text x="{x1+38}" y="{ly+11}">{html.escape(name)}</text>')
    open(out, "w", encoding="utf-8").write(_svg(W, H, "".join(b)))


def chart_levels(title, lev, out):
    W, H, x0, y0, x1, y1 = 760, 420, 70, 50, 640, 330
    n = len(lev)
    ymax = max(lev) * 1.1
    cp = [lt / 2 ** l for l, lt in enumerate(lev)]
    bw = (x1 - x0) / n
    b = [f'<text x="{(x0+x1)//2}" y="26" text-anchor="middle" font-size="15" font-weight="bold">{html.escape(title)}</text>']
    for k in range(6):
        y = y1 - (y1 - y0) * k / 5
        b.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#e6e6e6"/>'
                 f'<text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" fill="#555">{ymax*k/5:.2f}</text>')
    for l in range(n):
        hx = x0 + bw * l
        for j, (v, c) in enumerate(((lev[l], COLORS[0]), (cp[l], COLORS[1]))):
            h = (y1 - y0) * v / ymax
            b.append(f'<rect x="{hx+bw*0.1+j*bw*0.4:.1f}" y="{y1-h:.1f}" width="{bw*0.4:.1f}" height="{h:.1f}" fill="{c}"/>')
        b.append(f'<text x="{hx+bw/2:.1f}" y="{y1+16}" text-anchor="middle">{l}</text>')
    b.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#888"/>')
    b.append(f'<text x="{(x0+x1)//2}" y="{y1+36}" text-anchor="middle">nivel del árbol (0 = raíz)</text>')
    b.append(f'<text x="18" y="{(y0+y1)//2}" text-anchor="middle" transform="rotate(-90 18 {(y0+y1)//2})">segundos</text>')
    for j, (nm, c) in enumerate((("trabajo del nivel (suma)", COLORS[0]), ("aporte a la ruta crítica (t/2^l)", COLORS[1]))):
        b.append(f'<rect x="{x1+12}" y="{y0+18*j}" width="12" height="12" fill="{c}"/><text x="{x1+30}" y="{y0+18*j+11}" font-size="11">{nm}</text>')
    open(out, "w", encoding="utf-8").write(_svg(W, H, "".join(b)))


# ------------------------------------------------------------------------ informe
class Doc:
    def __init__(self):
        self.md, self.ht = [], []

    def h(self, lvl, t):
        self.md.append(f"\n{'#'*lvl} {t}\n")
        self.ht.append(f"<h{lvl}>{html.escape(t)}</h{lvl}>")

    def p(self, t):
        self.md.append(t + "\n")
        self.ht.append(f"<p>{html.escape(t)}</p>")

    def table(self, head, rows):
        self.md.append("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
        self.md.extend("| " + " | ".join(str(c) for c in r) + " |" for r in rows)
        self.md.append("")
        t = "<table><tr>" + "".join(f"<th>{html.escape(h)}</th>" for h in head) + "</tr>"
        t += "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
        self.ht.append(t + "</table>")

    def fig(self, path, cap):
        self.md.append(f"![{cap}]({os.path.basename(path)})\n")
        svg = open(path, encoding="utf-8").read()
        self.ht.append(f"<figure>{svg}<figcaption>{html.escape(cap)}</figcaption></figure>")


def main():
    os.makedirs(RES, exist_ok=True)
    clean = load("seq_clean.csv")
    if not clean:
        raise SystemExit(
            f"ERROR: no hay datos en {RES}\n"
            "       Falta seq_clean.csv (línea base secuencial). Ejecutá primero:\n"
            "         bash profiling/run_seq_profile.sh"
        )
    prof = load("seq_prof.csv")
    levs = load("seq_levels.csv")
    runs = load("amdahl_runs.csv")
    pref = load("amdahl_prefix.csv")
    cap = load("capacity.csv")
    ab = load("pin_ab.csv")
    bm = load("bench_merge.csv", quiet=True)
    doc = Doc()
    doc.h(1, "Ley de Amdahl y ruta crítica: dc vs par")

    # ---- capacidad efectiva ------------------------------------------------
    cap_eff = {}
    if cap:
        t1 = med(col(cap, "seconds", P=1))
        if not t1:
            WARN.append("capacity.csv no tiene filas P=1: no se puede calcular capacidad(P); se usa P nominal.")
        for P in sorted({int(r["P"]) for r in cap if (r.get("P") or "").isdigit()}):
            reps = sorted({r["rep"] for r in cap if r["P"] == str(P)})
            vals = []
            for rp in reps:
                ts = col(cap, "seconds", P=P, rep=rp)
                if t1 and ts and len(ts) == P:
                    vals.append(sum(t1 / x for x in ts))
                elif t1 and ts:
                    WARN.append(f"capacity.csv: P={P} rep={rp} tiene {len(ts)}/{P} copias válidas; repetición descartada.")
            if vals:
                cap_eff[P] = med(vals)
            elif t1:
                WARN.append(f"capacity.csv: no hay ninguna repetición completa para P={P}; se usa P nominal.")
    # ---- speedup interno de la fusión --------------------------------------
    merge_sp, merge_src = dict(DEFAULT_MERGE_SP), "valores de la Entrega 2 (1 corrida)"
    if bm:
        # El speedup interno depende del tamaño del span: mezclar tamaños en una
        # mediana invalida el cociente merge_seq/merge_par. Se usa un solo tamaño.
        sizes = {}
        for r in bm:
            try:
                sizes[int(float(r.get("size", "")))] = sizes.get(int(float(r.get("size", ""))), 0) + 1
            except (TypeError, ValueError):
                pass
        if len(sizes) > 1:
            keep = max(sizes, key=lambda s: sizes[s])
            WARN.append(f"bench_merge.csv tiene {len(sizes)} tamaños; se usa sólo size={keep} "
                        "porque el speedup interno depende del tamaño del span.")
            bm = [r for r in bm if r.get("size", "").strip() == str(keep)]
        elif sizes:
            keep = next(iter(sizes))
            bm = [r for r in bm if r.get("size", "").strip() == str(keep)]
        seq = med(col([r for r in bm if r["algo"] == "merge_seq" and r["stage"] == "total"], "seconds"))
        tmp = {}
        for P in sorted({int(r["P"]) for r in bm
                         if r["algo"] == "merge_par" and (r.get("P") or "").isdigit()}):
            v = med(col([r for r in bm if r["algo"] == "merge_par" and r["stage"] == "total"], "seconds", P=P))
            if seq and v:
                tmp[P] = seq / v
        if tmp:
            merge_sp, merge_src = {p: s for p, s in tmp.items() if p > 1}, "bench_merge.csv (medido)"
            p1 = tmp.get(1)
            if p1 and p1 < 0.9:
                WARN.append(f"merge_par(P=1) es {1/p1:.2f}x más lento que merge_seq: el speedup interno debe leerse contra merge_par(P=1).")
            if not merge_sp:
                WARN.append("bench_merge.csv no aportó ningún P>1: se vuelve a los valores de la Entrega 2.")
                merge_sp, merge_src = dict(DEFAULT_MERGE_SP), "valores de la Entrega 2 (1 corrida)"
        else:
            WARN.append("bench_merge.csv sin filas comparables: el speedup interno usa los valores "
                        "de la Entrega 2 (una sola corrida) y no está medido en esta sesión.")
    else:
        WARN.append("No existe bench_merge.csv: el speedup interno usa los valores de la Entrega 2 "
                    "(una sola corrida). Generá el archivo con ./bench_merge para que M2 sea medido.")
    for P, s in merge_sp.items():
        if s > P * 1.02:
            WARN.append(f"Speedup interno de la fusión superlineal (P={P}: {s:.2f}x); el modelo lo trunca a P. Revisar la línea base de bench_merge.")
    s_in = make_s_in(merge_sp)

    datasets = sorted({r["dataset"] for r in clean}, key=lambda d: dataset_n(d) or 0)
    summary_rows = []
    for ds in datasets:
        doc.h(2, f"Dataset {ds}")
        c = [r for r in clean if r["dataset"] == ds]
        T = med(col(c, "seconds"))
        setup, finish = med(col(c, "setup")), med(col(c, "finish"))
        leaf, merge = med(col(c, "leaf")), med(col(c, "merge"))
        root = med(col(c, "root_merge"))
        pr = [r for r in prof if r["dataset"] == ds]
        n_leaves = med(col(pr, "n_leaves")) or 1
        n_merges = med(col(pr, "n_merges"))
        evals = med(col(pr, "bterm_evals"))
        gext, gset, gbin, gwr = (med(col(pr, k)) for k in ("gap_extend", "gap_setup", "gap_binsearch", "gap_write"))
        mprof = med(col(pr, "merge"))

        # 1) frecuencia y costo de la parte crítica
        doc.h(3, "1. Parte crítica (fusión): frecuencia y costo")
        rows = [
            ["T_dc (mediana, s)", f(T)],
            ["tiempo en fusión (s) / % de T_dc", f"{f(merge)} / {f(100*merge/T,1) if merge and T else 'n/a'} %"],
            ["tiempo en hojas (s) / % de T_dc", f"{f(leaf)} / {f(100*leaf/T,1) if leaf and T else 'n/a'} %"],
            ["fusión raíz (s) / % de T_dc", f"{f(root)} / {f(100*root/T,1) if root and T else 'n/a'} %"],
            ["nº de fusiones (frecuencia)", fi(n_merges)],
            ["extensiones Ec. 3 = llamadas a rank (frecuencia)", fi(evals)],
            ["costo por extensión (ns) [build PROFILE]", f(1e9 * gext / evals, 0) if gext and evals else "n/a"],
            ["% del merge: gap_setup / búsq. binaria / extensión / escritura",
             " / ".join(f(100 * x / mprof, 1) if x is not None and mprof else "n/a" for x in (gset, gbin, gext, gwr))],
        ]
        doc.table(["Magnitud", "Valor"], rows)
        doc.p("Nota: la búsqueda binaria pesa casi 0 % del trabajo (una vez por fusión) pero domina la ruta crítica teórica del artículo; "
              "el trabajo real está en la extensión de la Ec. 3, que forma parte de la construcción del gap (Etapa 1).")

        # niveles
        L = [r for r in levs if r["dataset"] == ds]
        lev_t = []
        if L:
            for l in range(int(max(num(r["level"]) for r in L)) + 1):
                lev_t.append(med(col(L, "time", level=l)))
            if None in lev_t:
                WARN.append(f"{ds}: faltan niveles en seq_levels.csv; se omite el modelo M2.")
                lev_t = []
            else:
                s = sum(lev_t)
                lev_t = [x * (merge / s) for x in lev_t]  # normaliza al merge del build limpio
                p = os.path.join(RES, f"fig_amdahl_levels_{ds}.svg")
                chart_levels(f"Fusión por nivel y ruta crítica con fusión serial ({ds})", lev_t, p)
                doc.fig(p, "Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial")

        # 2) M1
        serial = (setup or 0) + (finish or 0)
        fs = serial / T if T else None
        pfx = None
        if pref:
            pp = [r for r in pref if r["dataset"] == ds]
            if pp:
                Pmax = max(int(r["P"]) for r in pp)
                pfx = med(col(pp, "par_prefix", P=Pmax))
        doc.h(3, "2. Modelo 1 (Amdahl clásico)")
        doc.table(["Parámetro", "Valor"], [
            ["f_s = (setup+finish)/T_dc", f(fs, 4)],
            ["S_max = 1/f_s", f(1 / fs, 1) if fs else "n/a"],
            ["par_prefix (Etapa 2 serial, s) / % de T_dc", f"{f(pfx,4)} / {f(100*pfx/T,2) if pfx and T else 'n/a'} %"],
        ])
        doc.p("S_max del clásico es muy alto y no explica el comportamiento: la limitación real es la estructura del árbol (Modelo 2).")

        d = None
        if lev_t:
            d = {"serial": serial, "leaf": leaf, "n_leaves": n_leaves, "lev": lev_t}
            tinf = span_serial_merge(d)
            doc.h(3, "3. Modelo 2 (ruta crítica del árbol)")
            doc.table(["Magnitud", "Valor"], [
                ["ruta crítica con fusión serial T_inf (s)", f(tinf)],
                ["techo de aceleración de parsm = T_dc / T_inf", f(T / tinf, 2) + "x"],
                ["fusión raíz como % de T_dc", f(100 * lev_t[0] / T, 1) + " %"],
                ["speedup interno de la fusión usado", ", ".join(f"P={p}: {s:.2f}x" for p, s in sorted(merge_sp.items())) + f"  [{merge_src}]"],
            ])
            summary_rows.append([ds, f(T), f(fs, 4), f(1 / fs, 1) if fs else "n/a", f(T / tinf, 2) + "x"])

        # 4) medido vs modelos
        R = [r for r in runs if r["dataset"] == ds]
        if not R:
            continue
        doc.h(3, "4. Medido vs modelos (mismo protocolo)")
        Tdc_m = med(col(R, "seconds", algo="dc"))
        if Tdc_m and T and abs(Tdc_m - T) / T > 0.05:
            WARN.append(f"{ds}: T_dc de amdahl_runs ({Tdc_m:.2f} s) difiere {100*abs(Tdc_m-T)/T:.1f} % del de seq_clean ({T:.2f} s). "
                        "Revisar pinning/estado térmico; los speedups usan el dc de amdahl_runs.")
        Tbase = Tdc_m or T
        Plist = sorted({int(r["P"]) for r in R if r["algo"] == "par"})
        T1 = med(col(R, "seconds", algo="par", P=1))
        rows, ms, m1, m2n, m2e, lo, hi, effs = [], [], [], [], [], [], [], []
        for P in Plist:
            xs = col(R, "seconds", algo="par", P=P)
            Tp = med(xs)
            S_dc = Tbase / Tp if Tp and Tbase else None
            S_p1 = T1 / Tp if Tp and T1 else None
            e = S_dc / P if S_dc else None
            kf = karp_flatt(S_p1, P)
            pe = cap_eff.get(P)
            if pe is None:
                if cap:
                    WARN.append(f"Sin capacidad medida para P={P}: 'M2 con P_eff' usa P nominal.")
                pe = float(P)
            a1 = amdahl(fs, P) if fs else None
            pm_n = (Tbase / predict_m2(d, P, s_in, prefix=pfx or 0)) if d and Tbase else None
            pm_e = (Tbase / predict_m2(d, pe, s_in, prefix=pfx or 0)) if d and Tbase else None
            ov = Tp - Tbase / P if Tp and Tbase else None
            cap_e = S_dc / pe if S_dc else None
            flag = []
            if S_p1 and S_p1 > P * 1.02:
                flag.append("superlineal vs par(1)")
            sp_ = spread_pct(xs)
            if sp_ and sp_ > 10:
                flag.append(f"dispersión {sp_:.0f} %")
            rows.append([P, f(Tp), f(sp_, 1), f(S_dc, 2), f(S_p1, 2), f(e, 2), f(kf, 3), f(ov, 2), f(cap_e, 2),
                         f(a1, 2), f(pm_n, 2), f(pm_e, 2), "; ".join(flag)])
            ms.append(S_dc); m1.append(a1); m2n.append(pm_n); m2e.append(pm_e); effs.append(e)
            lo.append(Tbase / max(xs) if xs and Tbase else None); hi.append(Tbase / min(xs) if xs and Tbase else None)
        doc.table(["P", "T_par (s)", "(max-min)/med %", "S vs dc", "S vs par(1)", "E=S/P", "Karp-Flatt", "O(P)=T-Tdc/P",
                   "S/capacidad", "Amdahl M1", "M2 nominal", "M2 con P_eff", "avisos"], rows)
        if Tdc_m and T1:
            doc.p(f"Sobrecosto de par(1) frente a dc: {100*(T1/Tdc_m-1):+.1f} %.")
        p = os.path.join(RES, f"fig_amdahl_speedup_{ds}.svg")
        series = [("ideal (P)", [float(P) for P in Plist], "dash", None),
                  ("Amdahl M1", m1, "dash", None),
                  ("M2 (P nominal)", m2n, "line", None),
                  ("M2 (P_eff medido)", m2e, "line", None),
                  ("medido (med., min-max)", ms, "pts", (lo, hi))]
        chart_lines(f"Aceleración vs dc, {ds}", Plist, series, "S(P) = T_dc / T_par(P)", p)
        doc.fig(p, "Aceleración medida (con rango min–max) frente a los modelos")
        p = os.path.join(RES, f"fig_amdahl_eff_{ds}.svg")
        chart_lines(f"Eficiencia E(P) = S/P, {ds}", Plist, [("E(P)", effs, "line", None)], "eficiencia", p, ymax=1.2)
        doc.fig(p, "Eficiencia de la versión paralela")
        with open(os.path.join(RES, f"amdahl_table_{ds}.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["P", "T_par", "spread_pct", "S_dc", "S_par1", "E", "karp_flatt", "overhead", "S_over_cap", "amdahl_m1", "m2_nominal", "m2_peff", "flags"])
            w.writerows(rows)

    # ---- resumen / capacidad / pinning --------------------------------------
    if summary_rows:
        doc.h(2, "Resumen de techos")
        doc.table(["dataset", "T_dc (s)", "f_s", "S_max clásico", "techo parsm (M2)"], summary_rows)
    if cap_eff:
        doc.h(2, "Capacidad efectiva de la CPU")
        doc.table(["P", "capacidad(P) (núcleos-P equivalentes)", "capacidad/P"],
                  [[P, f(v, 2), f(v / P, 2)] for P, v in sorted(cap_eff.items())])
        doc.p("capacidad(P) = suma de T1/T_i con P copias independientes de dc; incluye contención de memoria. "
              "Si capacidad(12) << 12, el límite de la eficiencia es de hardware (CPU híbrida), no del código.")
    if ab:
        doc.h(2, "A/B del pinning")
        rows = []
        for m in ("pinned", "free"):
            xs = col(ab, "seconds", mode=m)
            rows.append([m, len(xs), f(med(xs)), f(min(xs) if xs else None), f(max(xs) if xs else None), f(spread_pct(xs), 1)])
        doc.table(["modo", "n", "mediana (s)", "min", "max", "(max-min)/med %"], rows)
        a, b_ = spread_pct(col(ab, "seconds", mode="pinned")), spread_pct(col(ab, "seconds", mode="free"))
        if a is not None and b_ is not None:
            doc.p(f"Dispersión con pinning {a:.1f} % vs sin pinning {b_:.1f} % (misma sesión, orden alternado). "
                  "Con n pequeño es indicativo, no una prueba estadística.")
    if WARN:
        doc.h(2, "Avisos de validez")
        for w in dict.fromkeys(WARN):
            doc.p("- " + w)

    out_md = os.path.join(RES, "amdahl_report.md")
    open(out_md, "w", encoding="utf-8").write("\n".join(doc.md))
    css = ("body{font-family:Segoe UI,Arial,sans-serif;max-width:1000px;margin:2em auto;padding:0 1em}"
           "table{border-collapse:collapse;margin:1em 0;font-size:13px}td,th{border:1px solid #ccc;padding:4px 8px}"
           "th{background:#f0f0f0}figure{margin:1em 0}figcaption{color:#555;font-size:12px}")
    open(os.path.join(RES, "amdahl_report.html"), "w", encoding="utf-8").write(
        f"<!doctype html><meta charset='utf-8'><style>{css}</style>" + "\n".join(doc.ht))
    print("\n".join(doc.md))
    print(f"\nescrito: {out_md} (+ .html, tablas CSV y figuras SVG)")


if __name__ == "__main__":
    main()
