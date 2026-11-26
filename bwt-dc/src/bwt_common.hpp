#pragma once
// Piezas compartidas por la BWT divide y vencerás (secuencial y paralela):
// parámetros, codificación del alfabeto, comparación de sufijos, contexto,
// hojas (leaf_seq) y primitivas de rank/búsqueda usadas por los merges.
#include <algorithm>
#include <chrono>
#include <climits>
#include <cstdint>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

namespace bwtdc {

constexpr int kSent = -1;     // pending char: predecessor outside the chunk
constexpr int kOccBlk = 64;   // rank checkpoint every 64 positions

struct Params {
    int leaf = 32768;         // max chunk size solved directly
    int grain = 16384;        // block size of the parallel merge stages
    int task_cutoff = 262144; // chunks up to this size recurse sequentially; must be >= leaf
    int blocks_per_thread = 8; // parallel merge: upper bound on blocks per thread in each stage
    bool par_merge = true;    // parallel path only: false merges with merge_seq
};

// Rejects parameter values that would divide by zero or stall the recursion.
inline void validate_params(const Params& p) {
    if (p.leaf < 1) throw std::invalid_argument("Params::leaf must be >= 1");
    if (p.grain < 1) throw std::invalid_argument("Params::grain must be >= 1");
    if (p.blocks_per_thread < 1) throw std::invalid_argument("Params::blocks_per_thread must be >= 1");
    if (p.task_cutoff < p.leaf) throw std::invalid_argument("Params::task_cutoff must be >= Params::leaf");
}

// Effective block size of a parallel merge stage. libgomp runs a taskloop
// serially in the creating thread once it would generate more than 64 tasks per
// thread, so the block count is bounded by blocks_per_thread * team and grain_min
// only sets the smallest block.
inline int merge_grain(int span, int grain_min, int team, int blocks_per_thread) {
    const long long cap = static_cast<long long>(std::max(team, 1)) * blocks_per_thread;
    const long long g = (static_cast<long long>(span) + cap - 1) / cap;
    return static_cast<int>(std::max<long long>(grain_min, g));
}

inline long long merge_blocks(int span, int grain) {
    return (static_cast<long long>(span) + grain - 1) / grain;
}

// Positions, gap cells and suffix indexes are int: n + 1 must fit.
inline void validate_length(std::size_t n) {
    if (n >= static_cast<std::size_t>(INT_MAX)) throw std::length_error("text too long: n must be < INT_MAX");
}

// Wall-clock phases in seconds. t_leaf/t_merge are summed over the sequential
// recursion only; t_root_merge is the wall time of the top-level merge.
struct Timings {
    double t_setup = 0, t_build = 0, t_finish = 0;
    double t_leaf = 0, t_merge = 0, t_root_merge = 0;
};

// Per-stage wall time of one merge_par call. Only valid for an isolated merge:
// concurrent merges would write the same slots.
struct MergeStages {
    double occ = 0, occ_prefix = 0, inv_gap = 0, stage1 = 0, prefix = 0, stage3 = 0;
    long long blocks = 0;  // blocks per stage after bounding by the team size
};

inline double now_s() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

#ifdef PROFILE
// Instrumentation collected only when the translation unit is built with
// -DPROFILE. Nothing here exists in the normal build, so the algorithm and its
// output are unchanged. The counters are written by the sequential path (one
// thread); the parallel path only accumulates t_par_prefix, with omp atomic.
struct ProfileData {
    struct LevelStat {
        long long merges = 0;  // merges at this tree level
        long long chars = 0;   // sum of chunk spans (hi-lo) at this level
        double time = 0.0;     // accumulated wall time of those merges (s)
    };
    std::vector<LevelStat> levels;  // index 0 = root

    long long n_leaves = 0;
    long long n_merges = 0;
    long long merges_gt_cutoff = 0;  // span >  task_cutoff (parallel region in par)
    long long merges_le_cutoff = 0;  // span <= task_cutoff (sequential recursion in par)

    // merge_seq sub-phases, summed over every merge (s)
    double t_gap_setup = 0.0;      // occ checkpoints + C_L + inverse SA + gap zero
    double t_gap_binsearch = 0.0;  // initial count_less()
    double t_gap_extend = 0.0;     // right-to-left Eq.3 extension loop
    double t_gap_write = 0.0;      // interleave (Stage 2 write)

    // suffix comparisons inside cmp_suf
    long long cmp_calls = 0;
    long long cmp_chars = 0;
    long long cmp_max_chars = 0;

    // term b of Eq.3 (evaluations and how many were 1)
    long long bterm_evals = 0;
    long long bterm_true = 0;

    // parallel path: total time of the sequential prefix sum (Stage 2),
    // summed over every merge_par call. Accumulated with omp atomic.
    double t_par_prefix = 0.0;
};

inline ProfileData g_prof_data;        // reset at the start of each measured call
inline ProfileData* g_prof = nullptr;  // non-null only during the sequential path
inline bool g_count_cmp = false;       // true only during the sequential path
inline bool g_par_active = false;      // true while a parallel build is running
#endif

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
#ifdef PROFILE
    long long prof_chars = 0;
#endif
    const std::size_t n = t.size();
    const std::size_t len = n - static_cast<std::size_t>(a > b ? a : b);
    for (std::size_t i = 0; i < len; ++i) {
        uint8_t ca = t[static_cast<std::size_t>(a) + i];
        uint8_t cb = t[static_cast<std::size_t>(b) + i];
#ifdef PROFILE
        ++prof_chars;
#endif
        if (ca != cb) {
#ifdef PROFILE
            if (g_count_cmp) {
                ++g_prof->cmp_calls;
                g_prof->cmp_chars += prof_chars;
                if (prof_chars > g_prof->cmp_max_chars) g_prof->cmp_max_chars = prof_chars;
            }
#endif
            return ca < cb ? -1 : 1;
        }
    }
    const std::size_t la = n - static_cast<std::size_t>(a);
    const std::size_t lb = n - static_cast<std::size_t>(b);
#ifdef PROFILE
    if (g_count_cmp) {
        ++g_prof->cmp_calls;
        g_prof->cmp_chars += prof_chars;
        if (prof_chars > g_prof->cmp_max_chars) g_prof->cmp_max_chars = prof_chars;
    }
#endif
    return la == lb ? 0 : (la < lb ? -1 : 1);
}

struct Ctx {
    const std::vector<uint8_t>* tp;
    int n = 0, sigma = 0;
    Params p;
    Timings* tm = nullptr;  // null: no instrumentation
    MergeStages* ms = nullptr;  // null: no per-stage timing in merge_par
    std::vector<int> sa[2];  // chunk [lo,hi) lives at indexes [lo,hi)
    std::vector<int> b[2];   // BWT codes, kSent = pending
    std::vector<int> gap;    // work array, mL+1 cells at [lo,mid]
    std::vector<int> inv;    // work array, inverse SA of T_R over [mid,hi)
#ifdef PROFILE
    int cur_level = 0;  // recursion depth (root = 0); used only for per-level stats
#endif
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

}  // namespace bwtdc
