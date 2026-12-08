#!/usr/bin/env python3
"""Invariantes que impiden que el informe publique algo no medido.

Ejecutar:  python Scripts/test_amdahl_analysis.py
           python3 Scripts/test_amdahl_analysis.py   (dentro de WSL)

Cada prueba fija una regla de honestidad del analizador. Si una falla, el
informe volveria a publicar un numero que los datos no respaldan.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import amdahl_analysis as A


def bench_rows(size, seq, par):
    """Filas con la forma exacta de bench_merge.csv.

    seq: segundos de merge_seq. par: {P: segundos} de merge_par.
    """
    rows = [{"size": str(size), "algo": "merge_seq", "P": "1",
             "stage": "total", "seconds": repr(seq), "blocks": "1"}]
    for p, s in sorted(par.items()):
        rows.append({"size": str(size), "algo": "merge_par", "P": str(p),
                     "stage": "total", "seconds": repr(s), "blocks": "8"})
    return rows


class TestInternalMergeSpeedup(unittest.TestCase):
    def test_baseline_is_merge_par_1_not_merge_seq(self):
        """El speedup interno se mide contra merge_par(1); merge_seq no es la base."""
        ms = A.build_merge_speedup(bench_rows(5, seq=1.0, par={1: 0.9, 2: 0.45}))
        self.assertTrue(ms.measured)
        # 0.9/0.45 = 2.0 honesto; 1.0/0.45 = 2.22 seria el error viejo.
        self.assertAlmostEqual(ms.at(2, span=10), 2.0, places=6)

    def test_seq_vs_par1_is_reported_as_a_separate_crosscheck(self):
        ms = A.build_merge_speedup(bench_rows(5, seq=1.0, par={1: 0.9, 2: 0.45}))
        self.assertAlmostEqual(ms.seq_vs_par1[10], 1.0 / 0.9, places=6)

    def test_curve_never_exceeds_the_threads(self):
        ms = A.build_merge_speedup(
            bench_rows(5, seq=1.0, par={1: 1.0, 2: 0.4, 4: 0.2, 8: 0.1, 12: 0.08}))
        for q in (1, 2, 3, 4, 6, 8, 10, 12, 16):
            self.assertLessEqual(ms.at(q, span=10), q + 1e-9)

    def test_span_is_interpolated_between_measured_sizes(self):
        small = bench_rows(5, seq=1.0, par={1: 1.0, 12: 0.20})   # span 10
        large = bench_rows(25, seq=1.0, par={1: 1.0, 12: 0.33})  # span 50
        ms = A.build_merge_speedup(small + large)
        s10, s25, s50 = ms.at(12, span=10), ms.at(12, span=25), ms.at(12, span=50)
        self.assertAlmostEqual(s10, 5.0, places=6)
        self.assertAlmostEqual(s50, 3.0 / 0.99, places=6)
        self.assertTrue(s50 < s25 < s10, (s50, s25, s10))

    def test_span_outside_the_measured_range_uses_the_nearest(self):
        ms = A.build_merge_speedup(
            bench_rows(5, seq=1.0, par={1: 1.0, 12: 0.20})
            + bench_rows(25, seq=1.0, par={1: 1.0, 12: 0.33}))
        self.assertAlmostEqual(ms.at(12, span=500_000_000), ms.at(12, span=50), places=9)

    def test_absent_benchmark_is_not_measured(self):
        """Sin bench_merge.csv no hay curva: no se inventa una."""
        ms = A.build_merge_speedup([])
        self.assertFalse(ms.measured)
        self.assertIsNone(ms.at(4, span=1_000_000))
        self.assertIn("sin medir", ms.source.lower())


class TestCriticalPathModel(unittest.TestCase):
    def _d(self):
        return {"serial": 0.1, "leaf": 2.0, "n_leaves": 8,
                "lev": [1.0, 1.0, 1.0], "lev_span": [8_000_000.0, 4_000_000.0, 2_000_000.0]}

    def test_identity_at_one_effective_thread(self):
        """Con 1 hebra efectiva el modelo devuelve el trabajo total exacto."""
        d = self._d()
        total = d["serial"] + d["leaf"] + sum(d["lev"])
        got = A.predict_m2(d, P_eff=1.0, ms=A.build_merge_speedup(
            bench_rows(4, seq=1.0, par={1: 1.0})), prefix_frac=0.0)
        self.assertAlmostEqual(got, total, places=9)

    def test_prefix_is_not_double_counted(self):
        """El prefijo serial se aparta antes de escalar y se suma despues."""
        d = self._d()
        total = d["serial"] + d["leaf"] + sum(d["lev"])
        ms = A.build_merge_speedup(bench_rows(4, seq=1.0, par={1: 1.0}))
        self.assertAlmostEqual(
            A.predict_m2(d, P_eff=1.0, ms=ms, prefix_frac=0.25), total, places=9)

    def test_time_decreases_with_threads(self):
        d = self._d()
        ms = A.build_merge_speedup(
            bench_rows(4, seq=1.0, par={1: 1.0, 2: 0.5, 4: 0.3, 8: 0.25, 12: 0.22}))
        t1 = A.predict_m2(d, 1.0, ms)
        t2 = A.predict_m2(d, 2.0, ms)
        t4 = A.predict_m2(d, 4.0, ms)
        self.assertTrue(t4 < t2 < t1, (t1, t2, t4))

    def test_unmeasured_curve_produces_no_prediction(self):
        d = self._d()
        self.assertIsNone(A.predict_m2(d, 4.0, A.build_merge_speedup([])))

    def test_serial_merge_span_matches_the_closed_form(self):
        d = self._d()
        got = A.span_serial_merge(d)
        want = d["serial"] + d["leaf"] / d["n_leaves"] + sum(
            lt / 2 ** l for l, lt in enumerate(d["lev"]))
        self.assertAlmostEqual(got, want, places=9)

    def test_model_coverage_counts_levels_below_capacity(self):
        d = self._d()
        cov = A.model_coverage(d, P_eff=4.0)
        # nivel 0: 1 merge < 4 -> medido; nivel 1: 2 < 4 -> medido; nivel 2: 4 >= 4 -> asumido
        self.assertAlmostEqual(cov, 2.0 / 3.0, places=9)


class TestAmdahlConsistency(unittest.TestCase):
    def test_karp_flatt_recovers_the_serial_fraction(self):
        for fs in (0.0, 0.05, 0.2, 0.35):
            for P in (2, 4, 12):
                S = 1.0 / (fs + (1.0 - fs) / P)
                self.assertAlmostEqual(A.karp_flatt(S, P), fs, places=9)

    def test_declared_and_effective_fractions_are_separated(self):
        rows = [{"karp_flatt": "0.20"}, {"karp_flatt": "0.22"}]
        self.assertAlmostEqual(A.effective_serial_fraction(rows), 0.21, places=9)

    def test_operating_bound_is_the_minimum_of_both_limits(self):
        self.assertAlmostEqual(A.operating_bound(span_bound=4.30, capacity=4.04), 4.04)
        self.assertAlmostEqual(A.operating_bound(span_bound=4.21, capacity=6.00), 4.21)

    def test_limits_are_reported_as_indistinguishable_when_close(self):
        self.assertTrue(A.limits_indistinguishable(4.30, 4.04))
        self.assertFalse(A.limits_indistinguishable(4.21, 8.00))

    def test_sessions_with_the_same_dc_are_comparable(self):
        self.assertTrue(A.sessions_comparable(7.089, 6.996))

    def test_sessions_differing_by_a_swing_are_not_comparable(self):
        # Medido: mismo binario y mismos datos, 10M dc = 4.06 s y 7.09 s.
        self.assertFalse(A.sessions_comparable(7.089, 4.061))

    def test_missing_dc_makes_the_comparison_unavailable(self):
        self.assertFalse(A.sessions_comparable(None, 4.061))
        self.assertFalse(A.sessions_comparable(4.061, 0.0))


class TestBoundFlags(unittest.TestCase):
    """La comparación contra la cota usa el INTERVALO, no la mediana."""

    def test_point_above_bound_with_interval_covering_it_is_not_a_violation(self):
        # S=1.02 con IC 0.98-1.04 y cota 1.00: el intervalo contiene la cota.
        self.assertNotIn("excede", A.bound_flag(1.02, 0.98, 1.04, 1.00))

    def test_whole_interval_above_bound_is_flagged(self):
        self.assertIn("excede", A.bound_flag(4.6, 4.3, 4.9, 4.0))

    def test_interval_reaching_bound_is_noise_not_a_gap(self):
        self.assertIn("ruido", A.bound_flag(4.02, 3.35, 4.10, 4.04))

    def test_interval_clearly_below_bound_reports_a_real_gap(self):
        flag = A.bound_flag(3.72, 3.66, 3.79, 4.04)
        self.assertIn("bajo la cota", flag)
        self.assertIn("8 %", flag)

    def test_no_bound_means_no_flag(self):
        self.assertEqual(A.bound_flag(3.7, 3.6, 3.8, None), "")


class TestCriticalPartDerivations(unittest.TestCase):
    def test_extension_share_of_total(self):
        self.assertAlmostEqual(A.extension_share(0.7060, 0.8259), 0.5831, places=4)

    def test_ns_per_extension_uses_half_the_chars(self):
        self.assertAlmostEqual(A.ns_per_extension(chars=1000.0, seconds=1e-6), 2.0, places=9)

    def test_level_table_charges_exactly_the_level_time(self):
        rows = [{"level": "0", "merges": "1", "chars": "1000000", "time": "0.5"},
                {"level": "1", "merges": "2", "chars": "1000000", "time": "0.25"}]
        tab, scale = A.level_extension_rows(rows)
        self.assertEqual(len(tab), 2)
        self.assertAlmostEqual(scale, 1.0, places=12)
        self.assertAlmostEqual(tab[0]["ns_per_ext"], 1000.0, places=6)
        self.assertAlmostEqual(tab[1]["ns_per_ext"], 500.0, places=6)
        for r in tab:
            self.assertAlmostEqual(r["ns_per_ext"] * (r["chars"] / 2.0), 1e9 * r["time"],
                                   places=3)

    def test_level_times_are_normalised_to_the_target_total(self):
        rows = [{"level": "0", "chars": "1000", "time": "0.6"},
                {"level": "1", "chars": "1000", "time": "0.4"}]
        tab, scale = A.level_extension_rows(rows, target_total=0.8)
        self.assertAlmostEqual(scale, 0.8, places=12)
        self.assertAlmostEqual(sum(r["time"] for r in tab), 0.8, places=12)
        self.assertAlmostEqual(tab[0]["time_raw"], 0.6, places=12)
        self.assertAlmostEqual(tab[0]["time"] / tab[1]["time"], 1.5, places=12)

    def test_level_table_aggregates_repetitions(self):
        """Tres repeticiones del mismo nivel son UNA fila (mediana), no tres."""
        rows = [{"level": "0", "merges": "1", "chars": "1000",
                 "time": str(t), "avg_span": "1000"} for t in (0.5, 0.6, 0.7)]
        tab, _ = A.level_extension_rows(rows)
        self.assertEqual(len(tab), 1)
        self.assertAlmostEqual(tab[0]["time"], 0.6, places=9)
        self.assertEqual(tab[0]["reps"], 3)

    def test_level_table_keeps_levels_ordered(self):
        rows = [{"level": "1", "chars": "1000", "time": "0.1"},
                {"level": "0", "chars": "1000", "time": "0.2"}]
        self.assertEqual([r["level"] for r in A.level_extension_rows(rows)[0]], [0, 1])

    def test_sub_phase_residual_is_reported(self):
        residual = A.sub_phase_residual([0.246, 0.001, 3.378, 0.709], merge_total=4.4126)
        self.assertGreater(residual, 0.0)
        self.assertLess(residual, 0.1)


class TestStatistics(unittest.TestCase):
    def test_bootstrap_interval_brackets_the_median(self):
        lo, hi = A.bootstrap_median_ci([3.35, 3.75, 4.02, 4.07, 4.10])
        self.assertLessEqual(lo, 4.02)
        self.assertGreaterEqual(hi, 4.02)
        self.assertLess(lo, hi)

    def test_label_of_an_unmeasured_source_never_says_medido(self):
        ms = A.build_merge_speedup([])
        self.assertNotIn("medido", ms.source.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
