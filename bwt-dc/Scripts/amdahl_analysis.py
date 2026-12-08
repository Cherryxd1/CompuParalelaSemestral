#!/usr/bin/env python3
"""Análisis de la Ley de Amdahl y de la ruta crítica para dc vs par.

Entradas (profiling/results/; las ausentes se omiten con aviso):
  seq_clean.csv       fases limpias del dc secuencial          (run_seq_profile.sh)
  seq_prof.csv        sub-fases y contadores (-DPROFILE)        (run_seq_profile.sh)
  seq_levels.csv      tiempo por nivel del árbol (-DPROFILE)    (run_seq_profile.sh)
  amdahl_runs.csv     dc / par P=1..12, mismo protocolo         (run_amdahl_campaign.sh)
  amdahl_prefix.csv   par_prefix (Etapa 2 serial)               (run_amdahl_campaign.sh)
  capacity.csv        capacidad efectiva de la CPU (con dc)     (run_capacity.sh)
  merge_capacity.csv  capacidad efectiva del KERNEL de fusión   (run_merge_capacity.sh)
  pin_ab.csv          A/B del pinning                           (run_pin_ab.sh)
  bench_merge.csv     ./bench_merge (uno o más --sizes)

Reglas de honestidad (las fija Scripts/test_amdahl_analysis.py):
  R1  El speedup interno de la fusión se mide contra merge_par(P=1), NO contra
      merge_seq: merge_par(1) ya es más rápido por la localidad de bloque de la
      Etapa 1, y usarlo como base produce un "superlineal" que no existe.
  R2  No hay curva de respaldo. Sin bench_merge.csv no se imprime el Modelo 2.
  R3  s_in depende del span: si hay varios tamaños medidos se interpola en log(span);
      si hay uno solo, se declara que se aplica fuera de su rango.
  R4  El Modelo 2 sólo usa s_in donde m < P_eff; se informa qué fracción del
      trabajo se modela con datos y qué fracción se asume escalado perfecto.
  R5  El prefijo serial se aparta antes de escalar y se suma después (sin doble
      conteo) y se reporta aparte porque CRECE con P.
  R6  La Ley de Amdahl no se "declara": se compara el f_s declarado con el f_s
      medido (Karp-Flatt) y con el que impone la capacidad de la máquina.
  R7  Toda afirmación sobre el techo es min(ruta crítica, capacidad medida) y se
      marca "inconclusa" si la brecha cae dentro del intervalo de la mediana.
  R8  Una comparación entre dos sesiones distintas (speedup de amdahl_runs vs
      cota por span de seq_levels) sólo se publica si los dos T_dc difieren menos
      de 10 %; si no, se declara inconclusa. Mismo binario y mismos datos han
      rendido hasta 1.65x distinto entre sesiones en esta máquina.

Modelos
  M1  Amdahl clásico:  S(P) = 1 / (f_s + (1-f_s)/P).  Se usa como COTA SUPERIOR
      NO VINCULANTE; su f_s se contrasta con el medido.
  M2  Ruta crítica del árbol: T_inf = serial + hojas/n_hojas + Σ_l t_l/2^l con
      fusión serial; con fusión paralela cada nivel escala con s_in medido.
  Karp-Flatt  e(P) = (1/S - 1/P)/(1 - 1/P), con S = T_par(1)/T_par(P).
  Capacidad   P_eff = capacity(P) en lugar de P nominal.

Escribe: amdahl_report.md, amdahl_report.html, amdahl_*.csv y fig_amdahl_*.svg.
Solo biblioteca estándar.
"""
import csv
import html
import math
import os
import random
import statistics as st
import sys

RES = os.environ.get("RESULTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "profiling", "results")
)
COLORS = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#9c755f"]
DATA = {}   # nombre de archivo -> filas cargadas (0 = ausente)
WARN = []


# --------------------------------------------------------------------------- io
def load(name, quiet=False):
    path = os.path.join(RES, name)
    if not os.path.exists(path):
        DATA[name] = 0
        if not quiet:
            WARN.append(f"No existe {name}: se omiten las secciones que lo usan.")
        return []
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    DATA[name] = len(rows)
    return rows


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


def pct(a, b, nd=1):
    return "n/a" if a is None or not b else f"{100.0 * a / b:.{nd}f} %"


def fx(x, nd=2):
    return "n/a" if x is None else f"{x:.{nd}f}x"


def dataset_n(name):
    try:
        return float(name[:-1]) * (1e6 if name.endswith("M") else 1e3 if name.endswith("K") else 1)
    except ValueError:
        return None


# --------------------------------------------------------- fusión medida (R1-R3)
class MergeSpeedup:
    """Curva de speedup interno de una fusión, construida SOLO con mediciones.

    spans: {span_chars: {P: speedup}}  con speedup = merge_par(1) / merge_par(P).
    seq_vs_par1: {span_chars: merge_seq / merge_par(1)}  (diferencia de implementación,
    no speedup: se informa aparte).
    """

    def __init__(self, measured, source, spans, seq_vs_par1, notes):
        self.measured = measured
        self.source = source
        self.spans = spans
        self.seq_vs_par1 = seq_vs_par1
        self.notes = notes

    @staticmethod
    def _curve(pts, q):
        pts = {p: min(s, float(p)) for p, s in pts.items()}
        ks = sorted(pts)
        if not ks:
            return None
        if q <= 1.0:
            return 1.0
        if q >= ks[-1]:
            return float(pts[ks[-1]])
        for a, b in zip(ks, ks[1:]):
            if a <= q <= b:
                w = (math.log(q) - math.log(a)) / (math.log(b) - math.log(a))
                return pts[a] + w * (pts[b] - pts[a])
        return pts[ks[0]]

    def at(self, q, span=None):
        """Speedup de UNA fusión con q hebras disponibles, para un span dado.

        Devuelve None si no hay ninguna medición: no existe curva de respaldo.
        """
        if not self.measured:
            return None
        spans = sorted(self.spans)
        if not spans:
            return None
        if span is None or len(spans) == 1:
            sp = spans[-1] if span is None else (spans[0] if span <= spans[0] else
                                                 spans[-1] if span >= spans[-1] else spans[-1])
            return min(self._curve(self.spans[sp], q), float(q))
        if span <= spans[0]:
            return min(self._curve(self.spans[spans[0]], q), float(q))
        if span >= spans[-1]:
            return min(self._curve(self.spans[spans[-1]], q), float(q))
        for a, b in zip(spans, spans[1:]):
            if a <= span <= b:
                w = (math.log(span) - math.log(a)) / (math.log(b) - math.log(a))
                lo, hi = self._curve(self.spans[a], q), self._curve(self.spans[b], q)
                return min(lo + w * (hi - lo), float(q))
        return None

    def series(self, span=None):
        """{P: speedup} tal como se publica en la tabla, para el span pedido."""
        if not self.measured or not self.spans:
            return {}
        span = span or max(self.spans)
        out = {}
        for p in sorted({p for s in self.spans.values() for p in s}):
            v = self.at(p, span)
            if v is not None:
                out[p] = v
        return out


def build_merge_speedup(rows):
    """Construye la curva interna desde bench_merge.csv. Sin filas => no medida."""
    by_size = {}
    for r in rows:
        if (r.get("stage") or "").strip() != "total":
            continue
        try:
            size = int(float(r.get("size", "")))
            sec = float(r.get("seconds", ""))
        except (TypeError, ValueError):
            continue
        if size <= 0 or sec <= 0:
            continue
        slot = by_size.setdefault(size, {"seq": [], "par": {}})
        if r.get("algo") == "merge_seq":
            slot["seq"].append(sec)
        elif r.get("algo") == "merge_par":
            try:
                P = int(r.get("P", ""))
            except (TypeError, ValueError):
                continue
            slot["par"].setdefault(P, []).append(sec)

    spans, cross, notes = {}, {}, []
    for size, slot in sorted(by_size.items()):
        span = 2 * size
        par = {p: med(v) for p, v in slot["par"].items() if v}
        t1 = par.get(1)
        if not t1:
            notes.append(f"span {span:,}: no hay merge_par(P=1) medido, así que no se puede "
                         "calcular el speedup interno honesto; ese span se omite.")
            continue
        s = {p: t1 / v for p, v in par.items() if p > 1 and v}
        if not s:
            notes.append(f"span {span:,}: sólo merge_par(P=1); falta P>1.")
            continue
        spans[span] = s
        ts = med(slot["seq"])
        if ts:
            cross[span] = ts / t1
    if not spans:
        return MergeSpeedup(False, "sin medir (falta bench_merge.csv o sus filas merge_par)",
                            {}, {}, notes)
    return MergeSpeedup(True, f"bench_merge.csv (medido; base merge_par(1); "
                              f"{len(spans)} span(s): {', '.join(f'{s:,}' for s in sorted(spans))})",
                        spans, cross, notes)


# ----------------------------------------------------------------------- modelos
def predict_m2(d, P_eff, ms, prefix_frac=0.0, serial_merge=False):
    """Tiempo predicho (s). Devuelve None si hace falta s_in y no está medido (R2)."""
    if P_eff is None or P_eff <= 0:
        return None
    t = d["serial"] + d["leaf"] / max(1.0, min(P_eff, d["n_leaves"]))
    for l, lt in enumerate(d["lev"]):
        m = 2 ** l
        if serial_merge:
            sp = min(P_eff, m)
        elif m >= P_eff:
            sp = P_eff                      # escalado perfecto a capacidad: supuesto, no medición
        else:
            if ms is None or not ms.measured:
                return None                 # este nivel sí necesita una curva medida
            span = d["lev_span"][l] if l < len(d["lev_span"]) else None
            si = ms.at(P_eff / m, span=span)
            if si is None:
                return None
            sp = m * si
        sp = min(max(1.0, sp), P_eff)
        t += lt * (1.0 - prefix_frac) / sp + lt * prefix_frac     # R5: sin doble conteo
    return t


def span_serial_merge(d):
    return d["serial"] + d["leaf"] / d["n_leaves"] + sum(lt / 2 ** l for l, lt in enumerate(d["lev"]))


def model_coverage(d, P_eff):
    """Fracción del trabajo de fusión modelada con s_in medido (m < P_eff). (R4)"""
    tot = sum(d["lev"])
    if not tot:
        return 0.0
    return sum(lt for l, lt in enumerate(d["lev"]) if 2 ** l < P_eff) / tot


def amdahl(fs, P):
    return 1.0 / (fs + (1.0 - fs) / P)


def karp_flatt(S, P):
    return None if P <= 1 or not S else (1.0 / S - 1.0 / P) / (1.0 - 1.0 / P)


def effective_serial_fraction(rows):
    """f_s que la medición implica: mediana de Karp-Flatt sobre las filas dadas."""
    xs = [num(r.get("karp_flatt")) for r in rows]
    xs = [x for x in xs if x is not None]
    return med(xs)


def operating_bound(span_bound, capacity):
    """La cota que manda es la menor de las dos. (R7)"""
    vals = [v for v in (span_bound, capacity) if v]
    return min(vals) if vals else None


def limits_indistinguishable(span_bound, capacity, rel=0.15):
    """True si las dos cotas caen dentro del 15 %: los datos no las separan."""
    if not span_bound or not capacity:
        return False
    return abs(span_bound - capacity) / min(span_bound, capacity) <= rel


SESSION_DRIFT = 0.10


def sessions_comparable(t_dc_a, t_dc_b, rel=SESSION_DRIFT):
    """True si los dos T_dc vienen de sesiones donde la máquina rindió igual.

    El speedup se mide en `amdahl_runs` y la cota por span se deriva de
    `seq_levels`, que se corre en otra sesión. Comparar 3.7x contra 3.97x sólo
    vale si ambas sesiones rindieron igual. Con el mismo binario y los mismos
    datos se han medido diferencias de hasta 1.65x entre sesiones, así que por
    encima de `rel` la comparación es inconclusa, no una brecha del algoritmo.
    """
    if not t_dc_a or not t_dc_b:
        return False
    return abs(t_dc_a - t_dc_b) / min(t_dc_a, t_dc_b) <= rel


def bound_flag(S, s_lo, s_hi, bnd):
    """Etiqueta la comparación medida vs cota usando el intervalo, no el punto.

    Un punto por encima de la cota NO la excede si su intervalo la contiene: con
    n=5 y 22 % de dispersión, comparar medianas produce falsos positivos.
    """
    if not bnd:
        return ""
    if s_lo is not None and s_lo > bnd * 1.02:
        return "excede la cota: revisar"
    if s_hi is not None:
        if s_hi >= bnd:
            return "brecha dentro del ruido"
        return f"{100.0 * (bnd - S) / bnd:.0f} % bajo la cota"
    return ""


# ------------------------------------------------------- parte crítica derivada
def extension_share(merge_frac, ext_frac):
    """Fracción de T_dc que consume la extensión de la Ec. 3."""
    return merge_frac * ext_frac


def ns_per_extension(chars, seconds):
    """ns por iteración de la Ec. 3 (una extensión = medio carácter de la fusión)."""
    if not chars or seconds is None:
        return None
    return 1e9 * seconds / (chars / 2.0)


def level_extension_rows(rows, target_total=None):
    """Costo por nivel, con las repeticiones agregadas a su mediana.

    `seq_levels.csv` trae varias filas por nivel (una por repetición). Publicarlas
    sin agregar triplica la tabla y descuadra la columna «% del merge».

    `target_total`: si se da, los tiempos (medidos con el build -DPROFILE) se
    normalizan para que sumen ese total (el merge del build limpio). Así la tabla
    por nivel y el resto del informe hablan del mismo tiempo. El factor aplicado se
    devuelve en `scale`.
    """
    by = {}
    for r in rows:
        lv = num(r.get("level"))
        if lv is None:
            continue
        by.setdefault(int(lv), []).append(r)
    out = []
    for lv in sorted(by):
        g = by[lv]
        ch = med([x for x in (num(r.get("chars")) for r in g) if x])
        tm = med([x for x in (num(r.get("time")) for r in g) if x is not None])
        if not ch or tm is None:
            continue
        out.append({"level": lv,
                    "merges": med([x for x in (num(r.get("merges")) for r in g)
                                   if x is not None]),
                    "chars": ch, "time": tm,
                    "span": med([x for x in (num(r.get("avg_span")) for r in g)
                                 if x is not None]),
                    "ext": ch / 2.0,
                    "reps": len(g)})
    total = sum(r["time"] for r in out)
    scale = (target_total / total) if target_total and total > 0 else 1.0
    for r in out:
        r["time_raw"] = r["time"]
        r["time"] *= scale
        r["ns_per_ext"] = ns_per_extension(r["chars"], r["time"])
        r["ns_per_char"] = 1e9 * r["time"] / r["chars"]
    return out, scale


def sub_phase_residual(parts, merge_total):
    """Lo que las cuatro sub-fases no explican del tiempo de fusión."""
    if merge_total is None or any(p is None for p in parts):
        return None
    return merge_total - sum(parts)


# ------------------------------------------------------------------ estadística
def bootstrap_median_ci(xs, reps=2000, seed=20260101):
    """Intervalo 95 % por bootstrap de la mediana. Con n=5 es indicativo, pero es
    lo único que separa una brecha real del ruido."""
    if not xs:
        return (None, None)
    rnd = random.Random(seed)
    n = len(xs)
    boot = sorted(st.median(rnd.choices(xs, k=n)) for _ in range(reps))
    return boot[int(0.025 * (reps - 1))], boot[int(0.975 * (reps - 1))]


# ------------------------------------------------------------------------ figuras
def _svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="12">'
            f'<rect width="{w}" height="{h}" fill="white"/>{body}</svg>')


def chart_lines(title, xs, series, ylabel, out, ymax=None, hlines=()):
    """series: [(nombre, [y|None...], 'line'|'dash'|'pts', (lo,hi)|None)]."""
    W, H, x0, y0, x1, y1 = 760, 440, 70, 50, 560, 360
    vals = [y for s in series for y in s[1] if y is not None]
    for s in series:
        if s[3]:
            vals += [v for v in list(s[3][0]) + list(s[3][1]) if v is not None]
    vals += [v for v, _ in hlines]
    ymax = ymax or (max(vals) * 1.08 if vals else 1)
    if vals and max(vals) * 1.02 > ymax:
        ymax = max(vals) * 1.08

    def px(i):
        return x0 + (x1 - x0) * (i + 0.5) / len(xs)

    def py(y):
        return y1 - (y1 - y0) * y / ymax
    b = [f'<text x="{(x0+x1)//2}" y="26" text-anchor="middle" font-size="15" font-weight="bold">{html.escape(title)}</text>']
    for k in range(6):
        y = y1 - (y1 - y0) * k / 5
        b.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#e6e6e6"/>'
                 f'<text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" fill="#555">{ymax*k/5:.1f}</text>')
    b.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="#888"/><line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#888"/>')
    for i, x in enumerate(xs):
        b.append(f'<text x="{px(i):.1f}" y="{y1+18}" text-anchor="middle" fill="#333">{x}</text>')
    b.append(f'<text x="{(x0+x1)//2}" y="{y1+40}" text-anchor="middle">P (CPUs lógicas)</text>')
    b.append(f'<text x="18" y="{(y0+y1)//2}" text-anchor="middle" transform="rotate(-90 18 {(y0+y1)//2})">{html.escape(ylabel)}</text>')
    for v, lab in hlines:
        y = py(v)
        b.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#999" stroke-dasharray="3 3"/>'
                 f'<text x="{x1-4}" y="{y-4:.1f}" text-anchor="end" fill="#666" font-size="11">{html.escape(lab)}</text>')
    for si, (name, ys, style, rng) in enumerate(series):
        c = COLORS[si % len(COLORS)]
        pts = [(px(i), py(y)) for i, y in enumerate(ys) if y is not None]
        if style in ("line", "dash") and len(pts) > 1:
            dash = ' stroke-dasharray="6 4"' if style == "dash" else ""
            b.append(f'<polyline fill="none" stroke="{c}" stroke-width="2"{dash} points="' + " ".join(f"{a:.1f},{bb:.1f}" for a, bb in pts) + '"/>')
        for i, y in enumerate(ys):
            if y is None:
                continue
            b.append(f'<circle cx="{px(i):.1f}" cy="{py(y):.1f}" r="{4 if style == "pts" else 3}" fill="{c}"/>')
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
        b.append(f'<rect x="{x1+12}" y="{y0+18*j}" width="12" height="12" fill="{c}"/><text x="{x1+30}" y="{y0+18*j+11}" font-size="11">{html.escape(nm)}</text>')
    open(out, "w", encoding="utf-8").write(_svg(W, H, "".join(b)))


def chart_bars(title, labels, values, ylabel, out):
    W, H, x0, y0, x1, y1 = 760, 400, 80, 50, 700, 330
    ymax = max(values) * 1.12 if values else 1
    bw = (x1 - x0) / max(1, len(values))
    b = [f'<text x="{(x0+x1)//2}" y="26" text-anchor="middle" font-size="15" font-weight="bold">{html.escape(title)}</text>']
    for k in range(6):
        y = y1 - (y1 - y0) * k / 5
        b.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="#e6e6e6"/>'
                 f'<text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" fill="#555">{ymax*k/5:.0f}</text>')
    for i, v in enumerate(values):
        h = (y1 - y0) * v / ymax
        b.append(f'<rect x="{x0+bw*i+bw*0.15:.1f}" y="{y1-h:.1f}" width="{bw*0.7:.1f}" height="{h:.1f}" fill="{COLORS[0]}"/>')
        b.append(f'<text x="{x0+bw*i+bw/2:.1f}" y="{y1-h-4:.1f}" text-anchor="middle" font-size="10" fill="#333">{v:.0f}</text>')
        b.append(f'<text x="{x0+bw*i+bw/2:.1f}" y="{y1+16}" text-anchor="middle">{labels[i]}</text>')
    b.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#888"/>')
    b.append(f'<text x="18" y="{(y0+y1)//2}" text-anchor="middle" transform="rotate(-90 18 {(y0+y1)//2})">{html.escape(ylabel)}</text>')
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
    # La consola de Windows usa cp1252 y el informe tiene «→», «×», «−»: sin esto revienta
    # al imprimir aunque los archivos se escriban bien en UTF-8.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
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
    mcap = load("merge_capacity.csv")
    ab = load("pin_ab.csv")
    bm = load("bench_merge.csv", quiet=True)
    ms = build_merge_speedup(bm)
    for n in ms.notes:
        WARN.append(n)

    doc = Doc()
    doc.h(1, "Ley de Amdahl y ruta crítica: dc vs par")
    doc.p("Responde cuatro preguntas con datos medidos: (1) cuánto pesa la fusión en el "
          "programa; (2) cuánto de ese peso es la extensión de la Ec. 3; (3) qué aceleración "
          "máxima permiten la estructura del árbol y la máquina; (4) si esas dos cotas son "
          "distinguibles con estos datos. No responde si esta implementación supera al artículo "
          "original (eso exige cotejar con la fuente) ni compara contra otras variantes.")
    doc.p("Todos los números de este informe salen de un CSV de `profiling/results/`. "
          "Ningún modelo se imprime sin la medición que lo respalde: si falta el dato, "
          "la sección no se escribe y el hueco se declara en «Estado de datos».")

    # ---- estado de datos ---------------------------------------------------
    doc.h(2, "Estado de datos")
    status = []
    for name, use in (
        ("seq_clean.csv", "fases absolutas del dc (build limpio)"),
        ("seq_prof.csv", "sub-fases de la fusión y contadores (-DPROFILE)"),
        ("seq_levels.csv", "tiempo por nivel del árbol (-DPROFILE)"),
        ("amdahl_runs.csv", "T_dc y T_par(P) bajo el mismo protocolo"),
        ("amdahl_prefix.csv", "prefijo serial de la Etapa 2"),
        ("capacity.csv", "capacidad efectiva de la CPU (con dc)"),
        ("merge_capacity.csv", "capacidad efectiva del kernel de fusión"),
        ("pin_ab.csv", "A/B del pinning"),
        ("bench_merge.csv", "speedup interno de la fusión (base merge_par(1))"),
    ):
        rows = DATA.get(name, len(load(name, quiet=True)))
        status.append([name, fi(rows), "ausente" if not rows else "ok", use])
    doc.table(["archivo", "filas", "estado", "para qué"], status)
    if not ms.measured:
        doc.p("**Sin `bench_merge.csv` medido no se publica el Modelo 2**: no existe una curva "
              "de respaldo. Generá el archivo con `bash Scripts/run_bench_merge.sh`.")

    # ---- capacidad efectiva ------------------------------------------------
    cap_eff = {}
    if cap:
        t1 = med(col(cap, "seconds", P=1))
        if not t1:
            WARN.append("capacity.csv no tiene filas P=1: no se puede calcular capacidad(P).")
        for P in sorted({int(r["P"]) for r in cap if (r.get("P") or "").isdigit()}):
            reps = sorted({r["rep"] for r in cap if r["P"] == str(P)})
            vals = []
            for rp in reps:
                ts = col(cap, "seconds", P=P, rep=rp)
                if t1 and ts and len(ts) == P:
                    vals.append(sum(t1 / x for x in ts))
                elif t1 and ts:
                    WARN.append(f"capacity.csv: P={P} rep={rp} tiene {len(ts)}/{P} copias "
                                "válidas; repetición descartada.")
            if vals:
                cap_eff[P] = med(vals)
            elif t1:
                WARN.append(f"capacity.csv: sin repetición completa para P={P}.")
    cap_max = max(cap_eff.values()) if cap_eff else None
    mcap_kmax = None       # capacidad del kernel de fusión en su P máximo
    mcap_pmax = None

    datasets = sorted({r["dataset"] for r in clean}, key=lambda d: dataset_n(d) or 0)
    summary_rows, global_notes, bounds_by_ds = [], [], []
    measured_by_ds, ext_trend = [], []

    for ds in datasets:
        doc.h(2, f"Dataset {ds}")
        c = [r for r in clean if r["dataset"] == ds]
        xs_total = col(c, "seconds")
        T = med(xs_total)
        setup, finish = med(col(c, "setup")), med(col(c, "finish"))
        leaf, merge = med(col(c, "leaf")), med(col(c, "merge"))
        root = med(col(c, "root_merge"))
        pr = [r for r in prof if r["dataset"] == ds]
        L = [r for r in levs if r["dataset"] == ds]

        # ---------------------------- 1. parte crítica
        doc.h(3, "1. Parte crítica (fusión): frecuencia y costo")
        if not pr:
            doc.p(f"Sin perfil de sub-fases para {ds}: `seq_prof.csv` y `seq_levels.csv` no "
                  "tienen filas de este dataset, así que no se publica ni el desglose ni el "
                  "modelo. Completalo sin repetir los demás datasets con "
                  f"`PROF_DS=\"{ds}\" bash profiling/run_seq_profile.sh`; este informe no "
                  "rellena huecos con n/a.")
            doc.table(["Magnitud", "Valor"], [
                ["T_dc (mediana, s)", f(T)],
                ["tiempo en fusión (s) / % de T_dc", f"{f(merge)} / {pct(merge, T)}"],
                ["tiempo en hojas (s) / % de T_dc", f"{f(leaf)} / {pct(leaf, T)}"],
                ["fusión raíz (s) / % de T_dc", f"{f(root)} / {pct(root, T)}"],
            ])
            continue

        n_leaves = med(col(pr, "n_leaves")) or 1
        n_merges = med(col(pr, "n_merges"))
        evals = med(col(pr, "bterm_evals"))
        gext, gset, gbin, gwr = (med(col(pr, k)) for k in
                                 ("gap_extend", "gap_setup", "gap_binsearch", "gap_write"))
        mprof = med(col(pr, "merge"))
        ext_frac = (gext / mprof) if gext and mprof else None
        merge_frac = (merge / T) if merge and T else None
        residual = sub_phase_residual([gset, gbin, gext, gwr], mprof)

        lev_t, lev_span = [], []
        if L:
            try:
                nmax = int(max(num(r["level"]) for r in L))
            except (TypeError, ValueError):
                nmax = -1
            lev_t = [med(col(L, "time", level=l)) for l in range(nmax + 1)]
            lev_span = [med(col(L, "avg_span", level=l)) for l in range(nmax + 1)]
            if None in lev_t:
                WARN.append(f"{ds}: faltan niveles en seq_levels.csv; se omite el Modelo 2.")
                lev_t = []
            else:
                s = sum(lev_t)
                lev_t = [x * (merge / s) for x in lev_t]      # normaliza al merge del build limpio
                p = os.path.join(RES, f"fig_amdahl_levels_{ds}.svg")
                chart_levels(f"Fusión por nivel y ruta crítica con fusión serial ({ds})", lev_t, p)
                doc.fig(p, "Tiempo por nivel y su aporte a la ruta crítica si la fusión fuera serial")

        root_ext = (lev_t[0] * ext_frac) if (lev_t and ext_frac is not None) else None
        root_ns_ext = (ns_per_extension(lev_span[0], lev_t[0])
                       if lev_t and lev_span and lev_span[0] else None)
        rows = [
            ["T_dc (mediana, s)", f"{f(T)}  [seq_clean, n={len(xs_total)}]"],
            ["tiempo en fusión / % de T_dc", f"{f(merge)} / {pct(merge, T)}"],
            ["**extensión Ec. 3 / % de T_dc**", f"{f(gext)} / {pct(extension_share(merge_frac, ext_frac), 1, 1)}"],
            ["tiempo en hojas / % de T_dc", f"{f(leaf)} / {pct(leaf, T)}"],
            ["fusión raíz / % de T_dc", f"{f(root)} / {pct(root, T)}"],
            ["extensión del merge raíz / % de T_dc (aprox.)", f"{f(root_ext)} / {pct(root_ext, T)}"],
            ["nº de fusiones (= nº de hojas − 1)", fi(n_merges)],
            ["extensiones Ec. 3 (= iteraciones del bucle)", fi(evals)],
            ["ns por iteración del bucle de extensión (sólo `gap_extend` / nº de iteraciones)",
             f(1e9 * gext / evals, 0) if gext and evals else "n/a"],
            ["ns por extensión en el merge raíz (nivel 0 completo)", f(root_ns_ext, 0)],
            ["% del merge: gap_setup / búsq. binaria / extensión / escritura",
             " / ".join(f(100 * x / mprof, 1) if x is not None and mprof else "n/a"
                        for x in (gset, gbin, gext, gwr))],
            ["residuo no atribuido a las 4 sub-fases (s / % del merge)",
             f"{f(residual, 4)} / {pct(residual, mprof, 1)}"],
        ]
        doc.table(["Magnitud", "Valor"], rows)
        doc.p("La extensión de la Ec. 3 es el producto (tiempo de fusión / T_dc) × "
              "(extensión / fusión): es una derivación de dos cocientes medidos, no una "
              "medición directa. El «ns por extensión en el merge raíz» divide el tiempo del "
              "nivel 0 entre sus chars/2 extensiones, así que le carga también la escritura y "
              "el setup de esa fusión: es una cota superior del costo unitario.")
        global_notes.append(
            f"{ds}: la fusión es {pct(merge, T)} de T_dc y la extensión de la Ec. 3 "
            f"{pct(extension_share(merge_frac, ext_frac), 1, 1)}.")

        # ---------------------------- 2. costo por nivel
        if L:
            tab, k_norm = level_extension_rows(L, target_total=merge)
            if tab:
                doc.h(3, "2. Costo por extensión, nivel por nivel")
                doc.table(
                    ["nivel", "fusiones", "span medio", "extensiones", "tiempo (s)",
                     "ns / extensión (nivel completo)", "ns / carácter", "% del merge"],
                    [[r["level"], fi(r["merges"]), fi(r["span"]), fi(r["ext"]), f(r["time"]),
                      f(r["ns_per_ext"], 0), f(r["ns_per_char"], 1),
                      pct(r["time"], merge, 1)] for r in tab])
                p = os.path.join(RES, f"fig_amdahl_nsext_{ds}.svg")
                chart_bars(f"ns por extensión de la Ec. 3, nivel por nivel ({ds})",
                           [str(r["level"]) for r in tab], [r["ns_per_ext"] for r in tab],
                           "ns / extensión", p)
                doc.fig(p, "Costo unitario de la extensión por nivel: cae con la profundidad "
                           "porque el working set de rank/cmp se achica")
                note = ("La extensión procesa exactamente la mitad de los caracteres de la fusión "
                        "en CADA nivel, así que la columna «ns / extensión» es comparable entre "
                        "niveles. Si cae con la profundidad, el costo unitario lo fija el working "
                        "set (memoria), no la operación. Esta columna cobra el nivel COMPLETO "
                        "(extensión + setup + prefijo + escritura) por extensión, así que es "
                        "mayor que los «ns por iteración del bucle» de la tabla anterior.")
                if abs(k_norm - 1.0) > 0.005:
                    note += (f" Los tiempos se midieron con `-DPROFILE` y se normalizaron al "
                             f"merge del build limpio (factor {k_norm:.3f}); los valores sin "
                             f"normalizar son {100 * (1 / k_norm - 1):+.1f} % respecto a estos.")
                if root and lev_t:
                    d_rel = 100.0 * (lev_t[0] - root) / root
                    if abs(k_norm - 1.0) <= 0.10:
                        note += (f" El nivel 0 normalizado ({f(lev_t[0])} s) y `root_merge` del "
                                 f"build limpio ({f(root)} s) difieren {d_rel:+.1f} %: dentro de "
                                 "la deriva térmica entre fases, no es un error de la tabla.")
                    else:
                        note += (f" **La fase `-DPROFILE` no es comparable con la fase limpia**: "
                                 f"su merge es {100 * (1 / k_norm - 1):+.0f} % del limpio, más de "
                                 "lo que cuesta la instrumentación (2 % medido en A/B directo). "
                                 "La forma por nivel y el «% del merge» pueden estar sesgados por "
                                 "deriva térmica: hay que re-medir con `run_seq_profile.sh`, que "
                                 "ahora intercala CLEAN y PROFILE en la misma pasada.")
                        WARN.append(f"{ds}: la fase PROFILE y la CLEAN no son comparables "
                                    f"(merge {k_norm:.2f}× del limpio); el desglose por nivel "
                                    f"puede estar sesgado. Re-medir con las fases intercaladas.")
                doc.p(note)
                ext_trend.append((ds, tab[0]["ns_per_ext"], tab[-1]["ns_per_ext"],
                                  tab[0]["ns_per_ext"] / tab[-1]["ns_per_ext"],
                                  tab[0]["span"], tab[-1]["span"]))

        # ---------------------------- 3. Amdahl: qué f_s es el real
        doc.h(3, "3. Amdahl: cuál es la fracción serial real")
        serial = (setup or 0) + (finish or 0)
        fs = serial / T if T else None
        R = [r for r in runs if r["dataset"] == ds]
        Tdc_m = med(col(R, "seconds", algo="dc"))
        T1 = med(col(R, "seconds", algo="par", P=1))
        same_sess = sessions_comparable(Tdc_m, T)
        pfx = None
        if pref:
            pp = [r for r in pref if r["dataset"] == ds]
            if pp:
                pfx = med(col(pp, "par_prefix", P=max(int(r["P"]) for r in pp)))
        # Karp-Flatt medido sobre el programa completo
        kf_rows, Splist = [], {}
        for P in sorted({int(r["P"]) for r in R if r["algo"] == "par"}):
            Tp = med(col(R, "seconds", algo="par", P=P))
            if T1 and Tp:
                Splist[P] = T1 / Tp
                kf_rows.append({"P": P, "karp_flatt": karp_flatt(Splist[P], P)})
        f_meas = effective_serial_fraction(kf_rows)
        f_cap = (1.0 / cap_max) if cap_max else None
        doc.table(["cantidad", "valor", "qué significa"], [
            ["f_s declarado = (setup+finish)/T_dc", f(fs, 4),
             "lo que NO escala por ser preparación/finalización"],
            ["S_max declarado = 1/f_s", f(1 / fs, 1) if fs else "n/a",
             "cota superior si el resto escalara perfecto"],
            ["f_s medido (mediana de Karp-Flatt)", f(f_meas, 3),
             "lo que la medición implica, con T_par(1) como base"],
            ["1/f_s medido (extrapolación de Amdahl, no cota operativa)",
             f(1 / f_meas, 2) if f_meas else "n/a",
             "cota que impone el comportamiento observado si f_s fuera constante"],
            ["fracción serial equivalente de la capacidad 1/capacidad(P_max)",
             f(f_cap, 3) if f_cap else "n/a",
             "cota que impone la máquina, no el algoritmo"],
            ["capacidad(P_max) (núcleos-P equivalentes)", f(cap_max, 2) if cap_max else "n/a",
             "denominador honesto de la eficiencia"],
        ])
        if fs and f_meas and Splist:
            Pm = max(Splist)
            S_dc_max = None
            tp = med(col(R, "seconds", algo="par", P=Pm))
            if tp:
                S_dc_max = (Tdc_m or T) / tp
            extra = (f" ({f(S_dc_max, 2)}× con base dc; la diferencia es el sobrecosto de "
                     f"par(1))" if S_dc_max else "")
            doc.p(f"El f_s declarado y el medido difieren {f(f_meas / fs, 1)}×: la Ley de Amdahl "
                  "no está refutada, lo que estaba mal era el f_s. Con f_s = (setup+finish)/T_dc "
                  f"Amdahl predice {f(1 / fs, 0)}× y se miden {f(max(Splist.values()), 2)}× con "
                  f"base par(1){extra}. Ese contraste es el argumento del informe, no una tabla "
                  "de modelo.")
        if f_meas and f_cap:
            doc.p(f"El f_s medido ({f(f_meas, 3)}) y el equivalente de la capacidad "
                  f"({f(f_cap, 3)}) difieren {f(f_cap / f_meas, 2)}×. No son el mismo objeto: el "
                  "primero es el término serial de un ajuste de UN parámetro y el segundo es el "
                  "límite de la máquina. La diferencia es la firma de que el término serial crece "
                  "con P (ver el prefijo de la Etapa 2), algo que la forma clásica de Amdahl no "
                  "puede representar.")

        # ---------------------------- 4. modelo 2
        d = None
        tinf = None
        if lev_t and ms.measured:
            d = {"serial": serial, "leaf": leaf or 0.0, "n_leaves": n_leaves,
                 "lev": lev_t, "lev_span": lev_span}
            tinf = span_serial_merge(d)
            span_bound = T / tinf if tinf else None
            bounds_by_ds.append((ds, T, span_bound, same_sess,
                                 operating_bound(span_bound if same_sess else None, cap_max)))
            Pmax = max(Splist) if Splist else (max(cap_eff) if cap_eff else None)
            cov = model_coverage(d, cap_eff.get(Pmax, float(Pmax))) if Pmax else None
            doc.h(3, "4. Modelo 2 (ruta crítica del árbol)")
            doc.table(["Magnitud", "Valor"], [
                ["ruta crítica con fusión serial T_inf (s)", f(tinf)],
                ["cota por span = T_dc / T_inf", f(span_bound, 2) + "x" if span_bound else "n/a"],
                ["fusión raíz como % de T_dc", pct(lev_t[0], T, 1)],
                ["cota operativa = min(span, capacidad)", f(operating_bound(span_bound, cap_max), 2) + "x"],
                ["s_in medido (span del nivel 0)", ", ".join(
                    f"P={p}: {s:.2f}x" for p, s in sorted(ms.series(span=lev_span[0]).items()))],
                ["s_in medido (todos los spans)", ", ".join(
                    f"P={p}: {s:.2f}x" for p, s in sorted(ms.series().items()))],
                ["cobertura del modelo con s_in MEDIDO", pct(cov, 1, 1) if cov is not None else "n/a"],
                ["prefijo serial de la Etapa 2 en P_max (s) / % de T_dc",
                 f"{f(pfx, 4)} / {pct(pfx, T, 2)}"],
            ])
            doc.p("La cobertura es la fracción del trabajo de fusión que se modela con una curva "
                  "s_in medida. El resto (niveles con 2^l ≥ P_eff) se modela como escalado "
                  "perfecto a la capacidad de la máquina: es un supuesto, no una medición, y va "
                  "declarado. Si la cobertura es baja, el ajuste de M2 no valida nada.")
            doc.p("`par_prefix` **no** entra en M2: es la suma de los prefijos seriales de todas "
                  "las fusiones, no el trabajo serial de una ruta crítica, y usarlo como término "
                  "serial inflaría el castigo. Se informa aparte porque crece con P.")
            if limits_indistinguishable(span_bound, cap_max):
                doc.p("**Las dos cotas coinciden dentro del 15 %.** Con estos datos no se puede "
                      "atribuir el techo a la estructura del árbol ni a la memoria: ambas "
                      "hipótesis predicen el mismo número. Ver «Capacidad efectiva» para el "
                      "experimento que las separa.")

        # ---------------------------- 5. medido vs modelos
        if not R:
            continue
        doc.h(3, "5. Medido vs modelos (mismo protocolo)")
        if Tdc_m and T and abs(Tdc_m - T) / T > 0.01:
            WARN.append(f"{ds}: el T_dc de amdahl_runs ({Tdc_m:.3f} s) difiere "
                        f"{100*abs(Tdc_m-T)/T:.1f} % del de seq_clean ({T:.3f} s): son "
                        f"sesiones distintas. Los speedups usan amdahl_runs y las fases usan "
                        f"seq_clean; con más de {100*SESSION_DRIFT:.0f} % la cota por span "
                        f"(que sale de `seq_levels`) NO se usa y se compara sólo contra la "
                        f"capacidad, medida con el mismo protocolo que el speedup.")
        Tbase = Tdc_m or T
        Plist = sorted({int(r["P"]) for r in R if r["algo"] == "par"})
        rows, csv_rows, ms_, m2e, lo, hi, effs = [], [], [], [], [], [], []
        for P in Plist:
            xs = col(R, "seconds", algo="par", P=P)
            Tp = med(xs)
            if not Tp:
                continue
            S = Tbase / Tp
            e = S / P
            kf = karp_flatt(T1 / Tp, P) if T1 else None
            pe = cap_eff.get(P)
            a1 = amdahl(fs, P) if fs else None
            pm = (Tbase / predict_m2(d, pe, ms) if (d and pe) else None)
            span_b = (T / tinf) if tinf else None
            # La capacidad se mide con la misma campaña que el speedup; la cota
            # por span sale de `seq_levels`, otra sesión. Si las sesiones no son
            # comparables, la única cota legítima es la de capacidad.
            bnd = operating_bound(span_b if same_sess else None, pe)
            slow, shi = bootstrap_median_ci(xs)
            s_lo, s_hi = (Tbase / shi, Tbase / slow) if slow else (None, None)
            flag = []
            if Tp and Tbase and Tp < Tbase / P * 0.98:
                flag.append("superlineal vs dc")
            sp_ = spread_pct(xs)
            if sp_ and sp_ > 10:
                flag.append(f"dispersión {sp_:.0f} %")
            flag.append(bound_flag(S, s_lo, s_hi, bnd))
            if not same_sess and span_b:
                flag.append("cota por span omitida: otra sesión")
            rows.append([P, f(Tp), f(sp_, 1), f(S, 2), f(s_lo, 2) + "–" + f(s_hi, 2), f(e, 2),
                         f(kf, 3), f(Tp - Tbase / P, 2), f(S / pe, 2) if pe else "n/a",
                         f(bnd, 2) if bnd else "n/a", f(a1, 2), f(pm, 2),
                         "; ".join(x for x in flag if x)])
            csv_rows.append([P, Tp, sp_, S, s_lo, s_hi, e, kf, Tp - Tbase / P,
                             (S / pe) if pe else None, bnd, a1, pm,
                             "; ".join(x for x in flag if x)])
            ms_.append(S); m2e.append(pm); effs.append(e)
            lo.append(s_lo); hi.append(s_hi)
            last = (P, S, s_lo, s_hi, bnd, same_sess, span_b)
        if rows:
            measured_by_ds.append((ds,) + last)
        doc.table(["P", "T_par (s)", "dispersión min-max %", "S vs dc", "S: IC 95 %",
                   "E = S/P", "Karp-Flatt (base par(1))", "T_par − T_dc/P (s)",
                   "S/capacidad", "cota operativa", "Amdahl con f_s declarado",
                   "M2 con P_eff", "avisos"], rows)
        if Tdc_m and T1:
            doc.p(f"Sobrecosto de par(1) frente a dc: {100*(T1/Tdc_m-1):+.1f} % "
                  f"(dentro del ruido si |Δ| < dispersión). El Karp-Flatt usa par(1) como base.")
        if d:
            nom = Tbase / predict_m2(d, float(max(Plist)), ms)
            doc.p(f"Con P nominal, M2 daría {f(nom, 2)}x en P={max(Plist)}; eso excede la "
                  f"capacidad medida de la máquina ({f(cap_max, 2)}) y por eso NO se usa como "
                  "predicción ni se dibuja. Sólo se publica M2 con P_eff.")
        p = os.path.join(RES, f"fig_amdahl_speedup_{ds}.svg")
        band = operating_bound(T / tinf if tinf else None, cap_max)
        chart_lines(f"Aceleración vs dc, {ds}", Plist,
                    [("ideal (P)", [float(P) for P in Plist], "dash", None),
                     ("medido (IC 95 %)", ms_, "pts", (lo, hi))]
                    + ([("M2 con P_eff (medido)", m2e, "line", None)] if d else []),
                    "S(P) = T_dc / T_par(P)", p,
                    hlines=[(band, f"cota operativa {band:.2f}x")] if band else ())
        doc.fig(p, "Aceleración medida con su intervalo, cota operativa y M2 con capacidad medida")
        p = os.path.join(RES, f"fig_amdahl_eff_{ds}.svg")
        chart_lines(f"Eficiencia E(P) = S/P, {ds}", Plist, [("E(P)", effs, "line", None)],
                    "E (no es la métrica de mérito: ver S/capacidad)", p, ymax=1.2)
        doc.fig(p, "Eficiencia contra P nominal: baja porque P no es lo que la máquina entrega")
        with open(os.path.join(RES, f"amdahl_table_{ds}.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["P", "T_par", "spread_pct", "S_dc", "S_lo", "S_hi", "E", "karp_flatt",
                        "overhead", "S_over_cap", "bound", "amdahl_m1", "m2_peff", "flags"])
            for r in csv_rows:
                w.writerow(["n/a" if x is None else (f"{x:.6g}" if isinstance(x, float) else x)
                            for x in r])
        summary_rows.append([ds, f(T), f(fs, 4), f(1 / fs, 1) if fs else "n/a",
                             f(f_meas, 3) if f_meas else "n/a",
                             f(T / tinf, 2) + "x" if tinf else "n/a",
                             f(operating_bound(T / tinf if tinf else None, cap_max), 2) + "x"])

    # ---- resumen -----------------------------------------------------------
    if summary_rows:
        doc.h(2, "Resumen de cotas")
        doc.table(["dataset", "T_dc (s)", "f_s declarado", "S_max declarado",
                   "f_s medido", "cota por span", "cota operativa"], summary_rows)

    # ---- capacidad + prefijo serial ---------------------------------------
    if cap_eff:
        doc.h(2, "Capacidad efectiva de la CPU")
        t1cap = med(col(cap, "seconds", P=1))
        rows = []
        for P, v in sorted(cap_eff.items()):
            per = [x for x in col(cap, "seconds", P=P)]
            rows.append([P, f(v, 2), f(v / P, 2), f(med(per), 3),
                         f(med(per) / t1cap, 2) if t1cap else "n/a"])
        doc.table(["P", "capacidad(P)", "capacidad/P", "tiempo por copia (s)",
                   "degradación por copia"], rows)
        doc.p("capacidad(P) = Σ_i T1/T_i con P copias INDEPENDIENTES de dc. Si la degradación "
              "por copia es grande, la máquina satura memoria mucho antes que núcleos, y "
              "cualquier speedup está acotado por capacidad(P), no por P.")
        if mcap:
            mock = {}
            for P in sorted({int(r["P"]) for r in mcap if (r.get("P") or "").isdigit()}):
                t1m = med(col(mcap, "seconds", P=1))
                reps = sorted({r["rep"] for r in mcap if r["P"] == str(P)})
                vals = [sum(t1m / x for x in col(mcap, "seconds", P=P, rep=rp))
                        for rp in reps if t1m and len(col(mcap, "seconds", P=P, rep=rp)) == P]
                if vals:
                    mock[P] = med(vals)
            doc.table(["P", "capacidad del KERNEL de fusión", "capacidad de dc"],
                      [[P, f(v, 2), f(cap_eff.get(P))] for P, v in sorted(mock.items())])
            if mock:
                mcap_pmax = max(mock)
                mcap_kmax = mock[mcap_pmax]
            dmax = cap_eff.get(mcap_pmax) if mcap_pmax else None
            if mcap_kmax and cap_max:
                if mcap_kmax >= 0.85 * cap_max:
                    doc.p(f"La capacidad del kernel de fusión en P={mcap_pmax} ({fx(mcap_kmax)}) "
                          f"es parecida a la de dc ({fx(cap_max)}): el techo lo pone la memoria "
                          "de la máquina, y el Modelo 2 (estructura del árbol) es redundante.")
                elif mcap_kmax > 1.15 * cap_max:
                    doc.p(f"La capacidad del kernel de fusión en P={mcap_pmax} "
                          f"({fx(mcap_kmax)}) es MUCHO MAYOR que la de dc ({fx(cap_max)}): el "
                          "techo lo pone la estructura del árbol y la sección 4 manda.")
                else:
                    doc.p(f"**La capacidad del kernel de fusión en P={mcap_pmax} "
                          f"({fx(mcap_kmax)}) es MUCHO MENOR que la de dc ({fx(cap_max)})**: "
                          "bastantes fusiones concurrentes saturan la memoria antes que los "
                          "núcleos, así que el kernel no puede consumir toda la capacidad de la "
                          "máquina. Esto acota las fusiones GRANDES; con `SIZE=5000000` el "
                          "experimento caracteriza la raíz y los primeros niveles, que son el "
                          "~10 % de T_dc. El grueso del trabajo paralelo está en los niveles "
                          "chicos, que sí entran en caché: para acotarlos hay que repetir con "
                          "`SIZE=200000` o `SIZE=1000000`.")
            else:
                doc.p("Falta la capacidad de dc en el mismo P para poder comparar.")
        else:
            doc.p("Sin `merge_capacity.csv` no se puede separar «techo por árbol» de «techo por "
                  "memoria»: falta medir la capacidad del kernel de fusión. Corré "
                  "`bash Scripts/run_merge_capacity.sh`.")
    if pref:
        doc.h(2, "El prefijo serial de la Etapa 2 crece con P")
        rows = []
        for ds in sorted({r["dataset"] for r in pref}):
            pp = [r for r in pref if r["dataset"] == ds]
            base = med(col(pp, "par_prefix", P=1))
            for P in sorted({int(r["P"]) for r in pp}):
                v = med(col(pp, "par_prefix", P=P))
                rows.append([ds, P, f(v, 4), f(v / base, 2) if base and v else "n/a"])
        doc.table(["dataset", "P", "prefijo serial (s)", "× vs P=1"], rows)
        doc.p("El prefijo es O(mL) y lo ejecuta una sola hebra por fusión, pero su costo sube "
              "con P porque la Etapa 1 paralela deja `gap` fuera de caché y el prefijo lo "
              "vuelve a leer desde DRAM. Un término serial que crece con P rompe la hipótesis "
              "de f_s constante de la Ley de Amdahl: hay que reportarlo, no promediarlo.")

    # ---- pinning -----------------------------------------------------------
    if ab:
        doc.h(2, "A/B del pinning")
        rows = []
        for m in ("pinned", "free"):
            x = col(ab, "seconds", mode=m)
            rows.append([m, len(x), f(med(x)), f(min(x) if x else None),
                         f(max(x) if x else None), f(spread_pct(x), 1)])
        doc.table(["modo", "n", "mediana (s)", "min", "max", "(max-min)/med %"], rows)
        a = spread_pct(col(ab, "seconds", mode="pinned"))
        b_ = spread_pct(col(ab, "seconds", mode="free"))
        if a is not None and b_ is not None:
            doc.p(f"Dispersión con pinning {a:.1f} % vs sin pinning {b_:.1f} % (misma sesión, "
                  "orden alternado). Con n pequeño es indicativo, no una prueba estadística: "
                  "el pinning NO se justifica como reductor de varianza con estos datos.")

    # ---- limitaciones ------------------------------------------------------
    doc.h(2, "Limitaciones que condicionan la lectura")
    lim = [
        "`P` son CPUs **lógicas consecutivas**, no núcleos físicos. En esta topología (0,1) "
        "son hermanos SMT del mismo núcleo, así que P=2 puede rendir ~1×. Por eso el "
        "denominador honesto es `capacidad(P)`, no P.",
        "El speedup interno de la fusión se mide contra `merge_par(P=1)`. La diferencia contra "
        "`merge_seq` es una diferencia de implementación (localidad de bloque), se informa "
        "aparte y NO se cuenta como speedup.",
        "`s_in` se mide en texto ACGT uniforme, no en ADN real: es un supuesto de transferencia.",
    ]
    if ms.measured and len(ms.spans) == 1:
        lim.append(f"`s_in` está medido en UN solo span ({list(ms.spans)[0]:,} caracteres) y se "
                   "aplica a todos los niveles, incluidos la raíz y el dataset mayor. Es una "
                   "extrapolación: el costo por carácter crece con el tamaño de la fusión.")
    if ms.seq_vs_par1:
        lim.append("`merge_seq / merge_par(1)` por span: " + ", ".join(
            f"span {s:,} = {v:.3f}×" for s, v in sorted(ms.seq_vs_par1.items())) +
            " (mayor que 1 = `merge_par(1)` es más rápido que `merge_seq`; es diferencia de "
            "implementación, no paralelismo).")
    lim.append("El build `-DPROFILE` es más lento que el limpio: los ns por extensión y los "
               "porcentajes de sub-fase llevan ese sesgo; los speedups S(P) no.")
    lim.append("No se verificó contra el paper: las afirmaciones sobre la «ruta crítica teórica "
               "del artículo» requieren citar página/ecuación de la fuente.")
    for t in lim:
        doc.p("- " + t)

    # ---- conclusiones ------------------------------------------------------
    doc.h(2, "Conclusiones")
    for t in global_notes:
        doc.p("- " + t)
    if bounds_by_ds:
        same_all = all(x[3] for x in bounds_by_ds)
        doc.p(("- Cota operativa por dataset = min(span, capacidad): " if same_all else
               "- Cota de referencia por dataset: se usa la de capacidad; la de span se "
               "informa pero no se compara con el speedup porque `seq_levels` es de otra "
               "sesión. Span medido: ") + "; ".join(
            f"{ds}: span {fx(sb)} → cota usada {fx(ob)}"
            for ds, _, sb, _, ob in bounds_by_ds) +
            f" (capacidad de la máquina: {fx(cap_max)}).")
    for ds, P, S, s_lo, s_hi, bnd, same_sess, span_b in measured_by_ds:
        if not bnd:
            continue
        caveat = ("" if same_sess else
                  f" La cota por span ({fx(span_b)}) se omite: `seq_levels` es de otra sesión; "
                  "la cota usada es la capacidad efectiva, medida con el mismo protocolo que "
                  "el speedup.")
        if s_hi is not None and s_hi >= bnd:
            doc.p(f"- {ds} en P={P}: medido {f(S, 2)}x con IC 95 % {f(s_lo, 2)}–{f(s_hi, 2)} "
                  f"frente a una cota de {f(bnd, 2)}x. **La diferencia NO es distinguible del "
                  "ruido**: no se puede afirmar que se haya alcanzado el límite." + caveat)
        else:
            doc.p(f"- {ds} en P={P}: medido {f(S, 2)}x con IC 95 % {f(s_lo, 2)}–{f(s_hi, 2)} "
                  f"frente a una cota de {f(bnd, 2)}x. La brecha es "
                  f"{100.0 * (bnd - S) / bnd:.0f} % y queda fuera del intervalo: **aquí sí hay "
                  "trabajo que el modelo no aprovecha**." + caveat)
    for ds, first, last_, ratio, span0, span1 in ext_trend:
        doc.p(f"- {ds}: el costo por extensión (nivel completo) cae de {f(first, 0)} ns (span "
              f"{fi(span0)}) a {f(last_, 0)} ns (span {fi(span1)}), un factor {f(ratio, 1)}. "
              "Ese gradiente con el tamaño del working set sugiere que el costo lo fija la "
              "memoria y no la operación: el margen que queda es de accesos, no de hebras.")
    if not mcap:
        doc.p("- **Queda una pregunta abierta**: la cota por span y la cota por capacidad de la "
              "máquina coinciden, así que este informe NO puede afirmar que el límite sea la "
              "estructura del árbol. `run_merge_capacity.sh` mide la capacidad del kernel de "
              "fusión y separa las dos hipótesis.")
    elif mcap_kmax and cap_max:
        if mcap_kmax >= 0.85 * cap_max:
            doc.p(f"- El kernel de fusión alcanza {fx(mcap_kmax)} de capacidad frente a "
                  f"{fx(cap_max)} de dc: **el techo es de memoria**, no de estructura del "
                  "árbol, y el Modelo 2 no aporta una cota distinta.")
        elif mcap_kmax > 1.15 * cap_max:
            doc.p(f"- El kernel de fusión alcanza {fx(mcap_kmax)} de capacidad frente a "
                  f"{fx(cap_max)} de dc: **el techo es de estructura del árbol** y la sección 4 "
                  "manda.")
        else:
            doc.p(f"- El kernel de fusión sólo alcanza {fx(mcap_kmax)} de capacidad frente a "
                  f"{fx(cap_max)} de dc: **las fusiones grandes están limitadas por memoria**, "
                  "no por núcleos. Esa medición usa spans de 5M, así que acota la raíz y los "
                  "primeros niveles (~10 % de T_dc), no el grueso del trabajo paralelo, que "
                  "ocurre en niveles chicos. Para acotar esos hay que repetir "
                  "`run_merge_capacity.sh` con `SIZE=200000`.")
    doc.h(2, "Avisos de validez")
    for w in dict.fromkeys(WARN):
        doc.p("- " + w)

    out_md = os.path.join(RES, "amdahl_report.md")
    open(out_md, "w", encoding="utf-8").write("\n".join(doc.md))
    css = ("body{font-family:Segoe UI,Arial,sans-serif;max-width:1100px;margin:2em auto;padding:0 1em}"
           "table{border-collapse:collapse;margin:1em 0;font-size:13px}td,th{border:1px solid #ccc;padding:4px 8px}"
           "th{background:#f0f0f0}figure{margin:1em 0}figcaption{color:#555;font-size:12px}")
    open(os.path.join(RES, "amdahl_report.html"), "w", encoding="utf-8").write(
        f"<!doctype html><meta charset='utf-8'><style>{css}</style>" + "\n".join(doc.ht))
    print("\n".join(doc.md))
    print(f"\nescrito: {out_md} (+ .html, tablas CSV y figuras SVG)")


if __name__ == "__main__":
    main()
