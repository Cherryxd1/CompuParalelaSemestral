#pragma once
// Sequential divide-and-conquer BWT with gap-array merge.
// Skeleton of Hayashi & Taura (2013): full SA+BWT per chunk, checkpointed
// rank, byte-wise suffix compares. No sampled SA, no wavelet matrix, no DCS.
// Correct output, higher memory (~14 bytes/char). Parallel merge lands in T3.
#include <algorithm>
#include <cstdint>
#include <numeric>
#include <string>
#include <vector>

namespace bwtdc {

constexpr int kSent = -1;     // pending char: predecessor outside the chunk
constexpr int kOccBlk = 64;   // rank checkpoint every 64 positions

struct Params {
    int leaf = 32768;   // max chunk size solved directly (also task cutoff in T3)
    int grain = 16384;  // block size of the parallel merge stages in T3
};

struct Encoded {
    std::vector<uint8_t> t;  // codes, t.back() == 0 ('$')
    std::vector<char> back;  // back[c] = original byte; back[0] = '$'
    int sigma = 0;           // distinct codes including '$'
};

// Map bytes to 1..sigma-1 preserving order; '$' (original) is an error here:
// callers pass raw text WITHOUT sentinel, we append '$' as code 0.
inline Encoded encode(const std::string& raw) {
    bool seen[256] = {false};
    for (unsigned char b : raw) seen[b] = true;
    int code[256] = {0};
    std::vector<char> back;
    back.push_back('$');
    int next = 1;
    for (int b = 0; b < 256; ++b)
        if (seen[b]) {
            code[b] = next++;
            back.push_back(static_cast<char>(b));
        }
    Encoded e;
    e.t.resize(raw.size() + 1);
    for (std::size_t i = 0; i < raw.size(); ++i) e.t[i] = static_cast<uint8_t>(code[static_cast<unsigned char>(raw[i])]);
    e.t[raw.size()] = 0;
    e.back = std::move(back);
    e.sigma = next;
    return e;
}

inline int cmp_suf(const std::vector<uint8_t>& t, int a, int b) {
    const std::size_t n = t.size();
    const std::size_t len = n - static_cast<std::size_t>(a > b ? a : b);
    for (std::size_t i = 0; i < len; ++i) {
        uint8_t ca = t[static_cast<std::size_t>(a) + i];
        uint8_t cb = t[static_cast<std::size_t>(b) + i];
        if (ca != cb) return ca < cb ? -1 : 1;
    }
    const std::size_t la = n - static_cast<std::size_t>(a);
    const std::size_t lb = n - static_cast<std::size_t>(b);
    return la == lb ? 0 : (la < lb ? -1 : 1);
}

struct Ctx {
    const std::vector<uint8_t>* tp;
    int n = 0, sigma = 0;
    Params p;
    std::vector<int> sa[2];  // chunk [lo,hi) lives at indexes [lo,hi)
    std::vector<int> b[2];   // BWT codes, kSent = pending
    std::vector<int> gap;    // work array, mL+1 cells at [lo,mid]
    std::vector<int> inv;    // work array, inverse SA of T_R over [mid,hi)
};

inline void leaf_seq(Ctx& c, int lo, int hi, int d) {
    const auto& t = *c.tp;
    int* sa = c.sa[d].data() + lo;
    int* b = c.b[d].data() + lo;
    std::iota(sa, sa + (hi - lo), lo);
    std::sort(sa, sa + (hi - lo), [&](int x, int y) { return cmp_suf(t, x, y) < 0; });
    for (int i = 0; i < hi - lo; ++i) b[i] = (sa[i] > lo) ? t[static_cast<std::size_t>(sa[i] - 1)] : kSent;
}

inline int rank_ch(const int* b, const int* occ, int sigma, int ch, int k) {
    int blk = k / kOccBlk;
    int r = occ[static_cast<std::size_t>(blk) * static_cast<std::size_t>(sigma) + static_cast<std::size_t>(ch)];
    for (int i = blk * kOccBlk; i < k; ++i) r += (b[i] == ch);
    return r;
}

inline int count_less(const std::vector<uint8_t>& t, const int* saL, int mL, int j) {
    int lo = 0, hi = mL;
    while (lo < hi) {
        int m = lo + (hi - lo) / 2;
        if (cmp_suf(t, saL[m], j) < 0)
            lo = m + 1;
        else
            hi = m;
    }
    return lo;
}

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
        leaf_seq(c, lo, hi, dst);
        return;
    }
    int mid = lo + (hi - lo) / 2;
    build_seq(c, lo, mid, 1 - dst);
    build_seq(c, mid, hi, 1 - dst);
    merge_seq(c, lo, mid, hi, 1 - dst, dst);
}

// Input: raw text WITHOUT sentinel. Output: BWT string with '$'.
inline std::string bwt_dc_seq(const std::string& raw, Params p = Params()) {
    Encoded e = encode(raw);
    const int n = static_cast<int>(e.t.size());
    Ctx c;
    c.tp = &e.t;
    c.n = n;
    c.sigma = e.sigma;
    c.p = p;
    for (int d = 0; d < 2; ++d) {
        c.sa[d].assign(static_cast<std::size_t>(n), 0);
        c.b[d].assign(static_cast<std::size_t>(n), 0);
    }
    c.gap.assign(static_cast<std::size_t>(n) + 1, 0);
    c.inv.assign(static_cast<std::size_t>(n), 0);
    build_seq(c, 0, n, 0);
    std::string out(static_cast<std::size_t>(n), '$');
    for (int i = 0; i < n; ++i) {
        int v = c.b[0][static_cast<std::size_t>(i)];
        out[static_cast<std::size_t>(i)] = (v == kSent || v == 0) ? '$' : e.back[static_cast<std::size_t>(v)];
    }
    return out;
}

}  // namespace bwtdc
