#pragma once
// BWT divide y vencerás, versión PARALELA con OpenMP tasks.
// Comparte contexto, hojas y primitivas con la versión secuencial (bwt_common.hpp).
#include "bwt_common.hpp"
#include "bwt_seq.hpp"
#ifdef _OPENMP
#include <omp.h>
#endif

namespace bwtdc {

// Merge chunks [lo,mid) and [mid,hi) read from src; write result to dst.
// Task-parallel version: taskloop stages (safe inside recursion tasks) and a
// sequential exclusive prefix over gap.
inline void merge_par(Ctx& c, int lo, int mid, int hi, int src, int dst) {
    const auto& t = *c.tp;
    const int sigma = c.sigma;
    MergeStages* const ms = c.ms;
    double lap = ms ? now_s() : 0;
    const auto stage = [&](double MergeStages::*slot) {
        if (!ms) return;
        const double now = now_s();
        ms->*slot = now - lap;
        lap = now;
    };
    const int mL = mid - lo, mR = hi - mid;
#ifdef _OPENMP
    const int team = omp_get_num_threads();
#else
    const int team = 1;
#endif
    const int grain = merge_grain(std::max(mL, mR), c.p.grain, team, c.p.blocks_per_thread);
    if (ms) ms->blocks = std::max(merge_blocks(mL, grain), merge_blocks(mR, grain));
    const int* saL = c.sa[src].data() + lo;
    const int* saR = c.sa[src].data() + mid;
    const int* bL = c.b[src].data() + lo;
    const int* bR = c.b[src].data() + mid;
    int* gap = c.gap.data() + lo;
    int* inv = c.inv.data();

    // (0) occ checkpoints of B_L: per-row counts in parallel, prefix sequential.
    const int rows = mL / kOccBlk + 1;
    std::vector<int> occ_v(static_cast<std::size_t>(rows) * static_cast<std::size_t>(sigma), 0);
    int* occ = occ_v.data();
    if (rows > 1) {
#pragma omp taskgroup
        {
#pragma omp taskloop default(none) firstprivate(bL, occ, sigma) grainsize(std::max(1, grain / kOccBlk)) nogroup
            for (int r = 1; r < rows; ++r) {
                int* row = &occ[static_cast<std::size_t>(r) * static_cast<std::size_t>(sigma)];
                for (int i = (r - 1) * kOccBlk; i < r * kOccBlk; ++i)
                    if (bL[i] != kSent) row[bL[i]]++;
            }
        }
        stage(&MergeStages::occ);
        for (int r = 1; r < rows; ++r) {
            int* row = &occ[static_cast<std::size_t>(r) * static_cast<std::size_t>(sigma)];
            const int* prev = &occ[static_cast<std::size_t>(r - 1) * static_cast<std::size_t>(sigma)];
            for (int s = 0; s < sigma; ++s) row[s] += prev[s];
        }
    }
    stage(&MergeStages::occ_prefix);
    std::vector<int> cnt(static_cast<std::size_t>(sigma), 0);
    for (int s = 0; s < sigma; ++s) cnt[static_cast<std::size_t>(s)] = occ[static_cast<std::size_t>(rows - 1) * static_cast<std::size_t>(sigma) + static_cast<std::size_t>(s)];
    for (int i = (rows - 1) * kOccBlk; i < mL; ++i)
        if (bL[i] != kSent) cnt[static_cast<std::size_t>(bL[i])]++;
    cnt[t[static_cast<std::size_t>(mid - 1)]]++;
    std::vector<int> cl(static_cast<std::size_t>(sigma) + 1, 0);
    for (int s = 0; s < sigma; ++s) cl[static_cast<std::size_t>(s) + 1] = cl[static_cast<std::size_t>(s)] + cnt[static_cast<std::size_t>(s)];

    // (1) inverse SA of T_R, gap to zero.
#pragma omp taskgroup
    {
#pragma omp taskloop default(none) firstprivate(inv, saR) grainsize(grain) nogroup
        for (int r = 0; r < mR; ++r) inv[saR[r]] = r;
#pragma omp taskloop default(none) firstprivate(gap) grainsize(grain) nogroup
        for (int i = 0; i <= mL; ++i) gap[i] = 0;
    }

    stage(&MergeStages::inv_gap);

    // Stage 1: one T_R block per iteration; right-to-left chain inside a block
    // is sequential by construction, blocks run in parallel (atomics commute).
    const uint8_t lastL = t[static_cast<std::size_t>(mid - 1)];
    const int nb = (mR + grain - 1) / grain;
#pragma omp taskgroup
    {
#pragma omp taskloop default(none) shared(t, cl) firstprivate(mid, grain, hi, saL, mL, gap, lastL, inv, bL, occ, sigma) grainsize(1) nogroup
        for (int blk = 0; blk < nb; ++blk) {
            int js = mid + blk * grain;
            int je = js + grain < hi ? js + grain : hi;
            int k = count_less(t, saL, mL, je - 1);
#pragma omp atomic update
            gap[k]++;
            for (int j = je - 1; j > js;) {
                int s = j--;
                uint8_t ch = t[static_cast<std::size_t>(j)];
                int bterm = (ch == lastL && inv[mid] < inv[s]) ? 1 : 0;
                k = cl[ch] + rank_ch(bL, occ, sigma, ch, k) + bterm;
#pragma omp atomic update
                gap[k]++;
            }
        }
    }

    stage(&MergeStages::stage1);

    // Stage 2: sequential exclusive prefix, O(mL).
#ifdef PROFILE
    const double pp_t0 = g_par_active ? now_s() : 0.0;
#endif
    int run = 0;
    for (int i = 0; i <= mL; ++i) {
        int v = gap[i];
        gap[i] = run;
        run += v;
    }
    const int* P = gap;
#ifdef PROFILE
    if (g_par_active) {
        const double pp_dt = now_s() - pp_t0;
#ifdef _OPENMP
#pragma omp atomic
#endif
        g_prof_data.t_par_prefix += pp_dt;
    }
#endif
    stage(&MergeStages::prefix);

    // Stage 3: one B_L block per iteration; ranges [a0+P[a0], a1+P[a1]) disjoint.
    int* saO = c.sa[dst].data() + lo;
    int* bO = c.b[dst].data() + lo;
    const int nbL = (mL + grain - 1) / grain;
#pragma omp taskgroup
    {
#pragma omp taskloop default(none) firstprivate(grain, mL, P, saO, bO, saR, bR, bL, saL, lastL, mR) grainsize(1) nogroup
        for (int blk = 0; blk < nbL; ++blk) {
            int a0 = blk * grain;
            int a1 = a0 + grain < mL ? a0 + grain : mL;
            int r = P[a0], pos = a0 + P[a0];
            for (int a = a0; a < a1; ++a) {
                for (int re = P[a + 1]; r < re; ++r, ++pos) {
                    saO[pos] = saR[r];
                    bO[pos] = (bR[r] == kSent) ? lastL : bR[r];
                }
                saO[pos] = saL[a];
                bO[pos] = bL[a];
                ++pos;
            }
            if (a1 == mL)
                for (; r < mR; ++r, ++pos) {
                    saO[pos] = saR[r];
                    bO[pos] = (bR[r] == kSent) ? lastL : bR[r];
                }
        }
    }
    stage(&MergeStages::stage3);
}

inline void merge_dispatch(Ctx& c, int lo, int mid, int hi, int src, int dst) {
    const bool root = c.tm && lo == 0 && hi == c.n;
    const double t0 = root ? now_s() : 0;
    if (c.p.par_merge)
        merge_par(c, lo, mid, hi, src, dst);
    else
        merge_seq(c, lo, mid, hi, src, dst);
    if (root) c.tm->t_root_merge = now_s() - t0;
}

inline void build_par(Ctx& c, int lo, int hi, int dst) {
    if (hi - lo <= c.p.leaf) {
        leaf_seq(c, lo, hi, dst);
        return;
    }
    int mid = lo + (hi - lo) / 2;
    // Chunks up to task_cutoff recurse sequentially to avoid task overhead.
    if (hi - lo <= c.p.task_cutoff) {
        build_par(c, lo, mid, 1 - dst);
        build_par(c, mid, hi, 1 - dst);
        merge_dispatch(c, lo, mid, hi, 1 - dst, dst);
        return;
    }
#pragma omp task shared(c) firstprivate(lo, mid, dst)
    build_par(c, lo, mid, 1 - dst);
    build_par(c, mid, hi, 1 - dst);
#pragma omp taskwait
    merge_dispatch(c, lo, mid, hi, 1 - dst, dst);
}

inline int active_threads() {
#ifdef _OPENMP
    return omp_get_max_threads();
#else
    return 0;
#endif
}

// Input: raw text WITHOUT sentinel. Output: BWT string with '$'.
inline std::string bwt_dc_par(const std::string& raw, Params p = Params(), Timings* tm = nullptr) {
    validate_params(p);
    validate_length(raw.size() + 1);
#ifdef PROFILE
    g_prof_data = ProfileData{};
    g_par_active = true;
#endif
    const double t_in = now_s();
    Encoded e = encode(raw);
    const int n = static_cast<int>(e.t.size());
    Ctx c;
    c.tp = &e.t;
    c.n = n;
    c.sigma = e.sigma;
    c.p = p;
    c.tm = tm;
    for (int d = 0; d < 2; ++d) {
        c.sa[d].assign(static_cast<std::size_t>(n), 0);
        c.b[d].assign(static_cast<std::size_t>(n), 0);
    }
    c.gap.assign(static_cast<std::size_t>(n) + 1, 0);
    c.inv.assign(static_cast<std::size_t>(n), 0);
    const double t_built0 = now_s();
    if (n <= p.leaf) {
        leaf_seq(c, 0, n, 0);
    } else {
#pragma omp parallel
#pragma omp single
        build_par(c, 0, n, 0);
    }
    const double t_built1 = now_s();
#ifdef PROFILE
    g_par_active = false;
#endif
    std::string out(static_cast<std::size_t>(n), '$');
    for (int i = 0; i < n; ++i) {
        int v = c.b[0][static_cast<std::size_t>(i)];
        out[static_cast<std::size_t>(i)] = (v == kSent || v == 0) ? '$' : e.back[static_cast<std::size_t>(v)];
    }
    if (tm) {
        tm->t_setup = t_built0 - t_in;
        tm->t_build = t_built1 - t_built0;
        tm->t_finish = now_s() - t_built1;
    }
    return out;
}

}  // namespace bwtdc
