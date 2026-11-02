// Isolated merge microbenchmark: merge_seq vs merge_par on two sorted halves.
//   bench_merge [--sizes a,b,..] [--threads p,q,..] [--reps N] [--grain G] [--blocks-per-thread B]
// Sizes are the length of each half. Output (stdout): size,algo,P,rep,stage,seconds,blocks.
// Setup (text, both halves via build_seq) is outside the measured time. Every
// merge_par output is compared with merge_seq's; a mismatch aborts the run.
// Repetitions reuse the same data, so rep 1 is cold and later reps are warm; the
// first merge_par run follows merge_seq on the same buffers, so it is not cold.
// The destination is overwritten with a sentinel before every run so that a
// merge which skips cells cannot match the reference.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <sstream>
#include <string>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#endif

#include "bwt_par.hpp"
#include "bwt_seq.hpp"

namespace {

std::vector<long> parse_list(const std::string& s) {
    std::vector<long> out;
    std::stringstream ss(s);
    std::string tok;
    while (std::getline(ss, tok, ',')) out.push_back(std::strtol(tok.c_str(), nullptr, 10));
    return out;
}

struct Fixture {
    bwtdc::Encoded e;
    bwtdc::Ctx c;
    int half = 0;
};

void setup(Fixture& f, int half, const bwtdc::Params& p) {
    const std::size_t n = 2 * static_cast<std::size_t>(half);
    const char* al = "ACGT";
    std::mt19937_64 g(12345);
    std::string raw(n - 1, 'A');
    for (auto& ch : raw) ch = al[g() % 4];
    f.e = bwtdc::encode(raw);
    const int len = static_cast<int>(f.e.t.size());
    f.half = len / 2;
    bwtdc::Ctx& c = f.c;
    c.tp = &f.e.t;
    c.n = len;
    c.sigma = f.e.sigma;
    c.p = p;
    for (int d = 0; d < 2; ++d) {
        c.sa[d].assign(static_cast<std::size_t>(len), 0);
        c.b[d].assign(static_cast<std::size_t>(len), 0);
    }
    c.gap.assign(static_cast<std::size_t>(len) + 1, 0);
    c.inv.assign(static_cast<std::size_t>(len), 0);
    bwtdc::build_seq(c, 0, f.half, 0);
    bwtdc::build_seq(c, f.half, len, 0);
}

void poison_dst(bwtdc::Ctx& c) {
    std::fill(c.sa[1].begin(), c.sa[1].end(), -2);
    std::fill(c.b[1].begin(), c.b[1].end(), -2);
}

double seconds_since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

}  // namespace

int main(int argc, char** argv) {
    std::vector<long> sizes = {500000, 1000000, 2500000, 5000000, 25000000};
    std::vector<long> threads = {1, 2, 4, 8, 12};
    int reps = 5;
    bwtdc::Params p;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string k = argv[i];
        if (k == "--sizes") sizes = parse_list(argv[i + 1]);
        else if (k == "--threads") threads = parse_list(argv[i + 1]);
        else if (k == "--reps") reps = std::atoi(argv[i + 1]);
        else if (k == "--grain") p.grain = std::atoi(argv[i + 1]);
        else if (k == "--blocks-per-thread") p.blocks_per_thread = std::atoi(argv[i + 1]);
        else {
            std::fprintf(stderr, "unknown option %s\n", k.c_str());
            return 1;
        }
    }
    try {
        bwtdc::validate_params(p);
    } catch (const std::exception& ex) {
        std::fprintf(stderr, "%s\n", ex.what());
        return 1;
    }
    std::printf("size,algo,P,rep,stage,seconds,blocks\n");
    for (long size : sizes) {
        Fixture f;
        setup(f, static_cast<int>(size), p);
        bwtdc::Ctx& c = f.c;
        const int n = c.n, mid = f.half;

        std::vector<int> ref_sa, ref_b;
        for (int rep = 1; rep <= reps; ++rep) {
            poison_dst(c);
            const auto t0 = std::chrono::steady_clock::now();
            bwtdc::merge_seq(c, 0, mid, n, 0, 1);
            const double sec = seconds_since(t0);
            if (rep == 1) {
                ref_sa = c.sa[1];
                ref_b = c.b[1];
            } else if (c.sa[1] != ref_sa || c.b[1] != ref_b) {
                std::fprintf(stderr, "MISMATCH: merge_seq is not repeatable (size=%ld rep=%d)\n", size, rep);
                return 2;
            }
            std::printf("%ld,merge_seq,1,%d,total,%.6f,1\n", size, rep, sec);
        }

        for (long P : threads) {
#ifdef _OPENMP
            omp_set_num_threads(static_cast<int>(P));
#endif
            for (int rep = 1; rep <= reps; ++rep) {
                bwtdc::MergeStages st;
                c.ms = &st;
                int team = 1;
                poison_dst(c);
                const auto t0 = std::chrono::steady_clock::now();
#pragma omp parallel
#pragma omp single
                {
#ifdef _OPENMP
                    team = omp_get_num_threads();
#endif
                    bwtdc::merge_par(c, 0, mid, n, 0, 1);
                }
                const double sec = seconds_since(t0);
                c.ms = nullptr;
                if (team != P) {
                    std::fprintf(stderr, "thread count %d differs from requested P=%ld\n", team, P);
                    return 3;
                }
                if (c.sa[1] != ref_sa || c.b[1] != ref_b) {
                    std::fprintf(stderr, "MISMATCH: merge_par != merge_seq (size=%ld P=%ld rep=%d)\n", size, P, rep);
                    return 2;
                }
                const struct {
                    const char* name;
                    double v;
                } rows[] = {{"occ", st.occ},         {"occ_prefix", st.occ_prefix}, {"inv_gap", st.inv_gap},
                            {"stage1", st.stage1},   {"prefix", st.prefix},         {"stage3", st.stage3},
                            {"total", sec}};
                for (const auto& r : rows) std::printf("%ld,merge_par,%ld,%d,%s,%.6f,%lld\n", size, P, rep, r.name, r.v, st.blocks);
            }
        }
        std::fflush(stdout);
    }
    return 0;
}
