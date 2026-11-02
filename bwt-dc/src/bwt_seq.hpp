#pragma once
// BWT divide y vencerás, versión SECUENCIAL. Un solo hilo; es la línea
// base para medir el speedup de la versión OpenMP (bwt_par.hpp).
#include "bwt_common.hpp"

namespace bwtdc {

// Merge chunks [lo,mid) and [mid,hi) read from src; write result to dst.
inline void merge_seq(Ctx& c, int lo, int mid, int hi, int src, int dst) {
    const auto& t = *c.tp;
    const int sigma = c.sigma;
    const int mL = mid - lo, mR = hi - mid;
    const int* saL = c.sa[src].data() + lo;
    const int* saR = c.sa[src].data() + mid;
    const int* bL = c.b[src].data() + lo;
    const int* bR = c.b[src].data() + mid;
    int* gap = c.gap.data() + lo;
    int* inv = c.inv.data();

    // (0) occ checkpoints of B_L: row r counts B_L[0, 64r).
    const int rows = mL / kOccBlk + 1;
    std::vector<int> occ(static_cast<std::size_t>(rows) * static_cast<std::size_t>(sigma), 0);
    for (int r = 1; r < rows; ++r) {
        int* row = &occ[static_cast<std::size_t>(r) * static_cast<std::size_t>(sigma)];
        const int* prev = &occ[static_cast<std::size_t>(r - 1) * static_cast<std::size_t>(sigma)];
        for (int s = 0; s < sigma; ++s) row[s] = prev[s];
        for (int i = (r - 1) * kOccBlk; i < r * kOccBlk; ++i)
            if (bL[i] != kSent) row[bL[i]]++;
    }
    // C_L(c): chars of T[lo..mid) smaller than c.
    std::vector<int> cnt(static_cast<std::size_t>(sigma), 0);
    for (int s = 0; s < sigma; ++s) cnt[static_cast<std::size_t>(s)] = occ[static_cast<std::size_t>(rows - 1) * static_cast<std::size_t>(sigma) + static_cast<std::size_t>(s)];
    for (int i = (rows - 1) * kOccBlk; i < mL; ++i)
        if (bL[i] != kSent) cnt[static_cast<std::size_t>(bL[i])]++;
    cnt[t[static_cast<std::size_t>(mid - 1)]]++;  // B_L misses T[mid-1]
    std::vector<int> cl(static_cast<std::size_t>(sigma) + 1, 0);
    for (int s = 0; s < sigma; ++s) cl[static_cast<std::size_t>(s) + 1] = cl[static_cast<std::size_t>(s)] + cnt[static_cast<std::size_t>(s)];

    // (1) inverse SA of T_R, gap to zero.
    for (int r = 0; r < mR; ++r) inv[saR[r]] = r;
    std::fill(gap, gap + (mL + 1), 0);

    // Stage 1: build gap right-to-left with Eq. (merge).
    const uint8_t lastL = t[static_cast<std::size_t>(mid - 1)];
    int k = count_less(t, saL, mL, hi - 1);
    gap[k]++;
    for (int j = hi - 1; j > mid;) {
        int s = j--;
        uint8_t ch = t[static_cast<std::size_t>(j)];
        int bterm = (ch == lastL && inv[mid] < inv[s]) ? 1 : 0;
        k = cl[ch] + rank_ch(bL, occ.data(), sigma, ch, k) + bterm;
        gap[k]++;
    }

    // Stage 2 (sequential by design): interleave guided by gap.
    int* saO = c.sa[dst].data() + lo;
    int* bO = c.b[dst].data() + lo;
    int r = 0, pos = 0;
    for (int a = 0; a < mL; ++a) {
        for (int re = r + gap[a]; r < re; ++r, ++pos) {
            saO[pos] = saR[r];
            bO[pos] = (bR[r] == kSent) ? lastL : bR[r];
        }
        saO[pos] = saL[a];
        bO[pos] = bL[a];
        ++pos;
    }
    for (; r < mR; ++r, ++pos) {
        saO[pos] = saR[r];
        bO[pos] = (bR[r] == kSent) ? lastL : bR[r];
    }
}

inline void build_seq(Ctx& c, int lo, int hi, int dst) {
    if (hi - lo <= c.p.leaf) {
        const double t0 = c.tm ? now_s() : 0;
        leaf_seq(c, lo, hi, dst);
        if (c.tm) c.tm->t_leaf += now_s() - t0;
        return;
    }
    int mid = lo + (hi - lo) / 2;
    build_seq(c, lo, mid, 1 - dst);
    build_seq(c, mid, hi, 1 - dst);
    const double t0 = c.tm ? now_s() : 0;
    merge_seq(c, lo, mid, hi, 1 - dst, dst);
    if (c.tm) {
        const double dt = now_s() - t0;
        c.tm->t_merge += dt;
        if (lo == 0 && hi == c.n) c.tm->t_root_merge = dt;
    }
}

// Input: raw text WITHOUT sentinel. Output: BWT string with '$'.
inline std::string bwt_dc_seq(const std::string& raw, Params p = Params(), Timings* tm = nullptr) {
    validate_params(p);
    validate_length(raw.size() + 1);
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
    build_seq(c, 0, n, 0);
    const double t_built1 = now_s();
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
