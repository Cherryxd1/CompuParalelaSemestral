// Usage:
//   bwt check                 -> validate naive + sequential D&C + par determinism
//   bwt run dc SRC [nmax] [leaf] [grain]  -> one CSV line (sequential path)
//   bwt run par SRC [nmax] [leaf] [grain] -> one CSV line (OpenMP path)
//   bwt run parsm SRC [nmax] [leaf] [grain] -> like par, but merging with merge_seq
//   bwt verify SRC [nmax]     -> check every algorithm output by inverse BWT
//   bwt help                  -> print this help
// SRC is a file path or gen:N[:sigma] (deterministic synthetic text, seed 12345).
#include <algorithm>
#include <chrono>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <random>
#include <string>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#endif

#include "bwt.hpp"
#include "bwt_common.hpp"
#include "bwt_seq.hpp"
#include "bwt_par.hpp"

namespace {

int usage() {
    std::cout << "Usage:\n"
                 "  bwt check                           validate naive + seq + par determinism\n"
                 "  bwt run dc SRC [nmax] [leaf] [grain] one CSV line, sequential path\n"
                 "  bwt run par SRC [nmax] [leaf] [grain] one CSV line, OpenMP path\n"
                 "  bwt run parsm SRC [nmax] [leaf] [grain] like par, merging with merge_seq\n"
                 "  bwt verify SRC [nmax]               invert dc, par and parsm outputs back to the input\n"
                 "  bwt help                            print this help\n";
#ifdef PROFILE
    std::cout << "  bwt prof dc|par SRC [nmax] [leaf] [grain]  profile CSV line (needs -DPROFILE)\n";
#endif
    return 0;
}

void set_threads(int n) {
#ifdef _OPENMP
    omp_set_num_threads(n);
#else
    (void)n;
#endif
}

std::string pseudo_text(std::size_t n, unsigned sigma, std::uint64_t seed);
bool check_par_determinism();

bool check_merge_grain() {
    // The number of blocks of every stage must stay below libgomp's serialization
    // threshold (64 tasks per thread), so it is bounded by blocks_per_thread * team.
    long long worst = 0, checked = 0;
    bool ok = true;
    for (int bpt : {1, 2, 8, 32})
        for (int grain_min : {1, 512, 16384})
            for (int team = 1; team <= 64; ++team)
                for (long long span : {1000LL, 4096LL, 65536LL, 1000000LL, 5000000LL, 12500000LL, 25000000LL}) {
                    const int g = bwtdc::merge_grain(static_cast<int>(span), grain_min, team, bpt);
                    const long long blocks = bwtdc::merge_blocks(static_cast<int>(span), g);
                    ++checked;
                    worst = std::max(worst, blocks);
                    if (g < grain_min || blocks > static_cast<long long>(bpt) * team) {
                        if (ok)
                            std::cout << "merge_grain span=" << span << " grain_min=" << grain_min << " team=" << team << " bpt=" << bpt
                                      << " -> grain=" << g << " blocks=" << blocks << std::endl;
                        ok = false;
                    }
                }
    // Smaller than the minimum block size, the grain must not shrink below it.
    ok = ok && bwtdc::merge_grain(1000, 16384, 64, 8) == 16384;
    std::cout << "merge_grain " << checked << " cases, worst blocks=" << worst << " -> " << (ok ? "OK" : "FAIL") << std::endl;
    return ok;
}

bool check_timings() {
    const std::string raw = pseudo_text(300000, 4, 3);
    bwtdc::Params p;
    p.leaf = 1024;
    p.grain = 512;
    p.task_cutoff = 4096;
    set_threads(4);
    bool ok = true;
    for (bool par : {false, true}) {
        bwtdc::Timings tm;
        const auto t0 = std::chrono::steady_clock::now();
        if (par)
            bwtdc::bwt_dc_par(raw, p, &tm);
        else
            bwtdc::bwt_dc_seq(raw, p, &tm);
        const double total = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        bool pass = tm.t_setup > 0 && tm.t_build > 0 && tm.t_finish > 0 && tm.t_root_merge > 0 &&
                    tm.t_root_merge <= tm.t_build && tm.t_setup + tm.t_build + tm.t_finish <= total * 1.001;
        if (!par) pass = pass && tm.t_leaf > 0 && tm.t_merge > 0 && tm.t_leaf + tm.t_merge <= tm.t_build;
        std::cout << "timings " << (par ? "par" : "dc") << " -> " << (pass ? "OK" : "FAIL") << "\n";
        ok = ok && pass;
    }
    return ok;
}

// Inverse BWT through LF-mapping: an oracle that does not depend on any merge.
// Alphabet order is the encoded one ('$' first, then ascending bytes).
bool inverts_to(const std::string& bwt, const std::string& raw) {
    const std::size_t n = bwt.size();
    if (n != raw.size() + 1) return false;
    auto key = [](char ch) { return ch == '$' ? 0 : static_cast<int>(static_cast<unsigned char>(ch)) + 1; };
    std::vector<std::size_t> cnt(257, 0);
    std::vector<std::uint32_t> rank(n);
    for (std::size_t i = 0; i < n; ++i) rank[i] = static_cast<std::uint32_t>(cnt[static_cast<std::size_t>(key(bwt[i]))]++);
    std::vector<std::size_t> start(257, 0);
    for (std::size_t k = 1; k < 257; ++k) start[k] = start[k - 1] + cnt[k - 1];
    if (cnt[0] != 1) return false;
    std::size_t row = 0;
    for (std::size_t k = n - 1; k-- > 0;) {
        if (bwt[row] != raw[k]) return false;
        const auto kk = static_cast<std::size_t>(key(bwt[row]));
        row = start[kk] + rank[row];
    }
    return true;
}

std::string gen_text(std::mt19937_64& g, std::size_t n, unsigned sigma, int kind) {
    const char* al = "ACGTNRYKMSWBDHV";
    std::string t(n, 'A');
    if (kind == 0) {
        for (auto& ch : t) ch = al[g() % sigma];
    } else if (kind == 1) {
        const std::size_t plen = 1 + g() % 8;
        std::string pat(plen, 'A');
        for (auto& ch : pat) ch = al[g() % sigma];
        for (std::size_t i = 0; i < n; ++i) t[i] = pat[i % plen];
    } else {
        for (std::size_t i = 0; i < n;) {
            const char ch = al[g() % sigma];
            const std::size_t run = 1 + g() % 200;
            for (std::size_t j = 0; j < run && i < n; ++j, ++i) t[i] = ch;
        }
    }
    return t;
}

bool check_property_vs_naive() {
    // Random, periodic and run-heavy texts with random leaf/grain/task_cutoff, against bwt_naive.
    std::mt19937_64 g(20261102);
    set_threads(4);
    int fails = 0;
    constexpr int kCases = 4000;
    for (int i = 0; i < kCases; ++i) {
        const int kind = static_cast<int>(g() % 3);
        // Periodic texts make every suffix comparison O(n): keep them short.
        const std::size_t n = 1 + g() % (kind == 1 ? 400 : 3000);
        const unsigned sigma = 1 + static_cast<unsigned>(g() % 15);
        const std::string raw = gen_text(g, n, sigma, kind);
        bwtdc::Params p;
        p.leaf = 2 + static_cast<int>(g() % 999);
        p.grain = 1 + static_cast<int>(g() % 512);
        p.task_cutoff = p.leaf + static_cast<int>(g() % (4 * static_cast<unsigned>(p.leaf)));
        const std::string want = bwtdc::bwt_naive(raw + "$");
        const bool okd = bwtdc::bwt_dc_seq(raw, p) == want;
        const bool okp = bwtdc::bwt_dc_par(raw, p) == want;
        if (!okd || !okp) {
            if (fails++ < 5)
                std::cout << "property case " << i << " n=" << n << " sigma=" << sigma << " leaf=" << p.leaf << " grain=" << p.grain
                          << " dc=" << okd << " par=" << okp << std::endl;
        }
    }
    std::cout << "property " << kCases << " texts vs naive: failures=" << fails << " -> " << (fails == 0 ? "OK" : "FAIL") << std::endl;
    return fails == 0;
}

bool check_inverse_oracle() {
    bool ok = inverts_to("sbnn$aaa", "bananas") && !inverts_to("sbnn$aaa", "bananab") && !inverts_to("bsnn$aaa", "bananas");
    std::cout << "inverse oracle self-test -> " << (ok ? "OK" : "FAIL") << std::endl;
    std::mt19937_64 g(99);
    bwtdc::Params p;
    p.leaf = 2048;
    p.grain = 1024;
    p.task_cutoff = 16384;
    set_threads(4);
    int fails = 0;
    for (int i = 0; i < 8; ++i) {
        const std::size_t n = 100000 + g() % 400000;
        const std::string raw = gen_text(g, n, 1 + static_cast<unsigned>(g() % 15), 2 * (i % 2));
        const bool okd = inverts_to(bwtdc::bwt_dc_seq(raw, p), raw);
        const bool okp = inverts_to(bwtdc::bwt_dc_par(raw, p), raw);
        if (!okd || !okp) {
            ++fails;
            std::cout << "inverse n=" << n << " dc=" << okd << " par=" << okp << std::endl;
        }
    }
    std::cout << "inverse oracle 8 texts of 100K-500K: failures=" << fails << " -> " << (fails == 0 ? "OK" : "FAIL") << std::endl;
    return ok && fails == 0;
}


template <class E, class F>
bool throws_as(F&& f) {
    try {
        f();
    } catch (const E&) {
        return true;
    } catch (...) {
    }
    return false;
}

bool check_validation() {
    bool ok = true;
    auto expect = [&](const char* what, bool pass) {
        std::cout << "validate " << what << " -> " << (pass ? "OK" : "FAIL") << "\n";
        ok = ok && pass;
    };
    auto bad = [](int leaf, int grain, int cutoff) {
        bwtdc::Params p;
        p.leaf = leaf;
        p.grain = grain;
        p.task_cutoff = cutoff;
        return p;
    };
    const std::string raw = "mississippi";
    expect("leaf=0 seq", throws_as<std::invalid_argument>([&] { bwtdc::bwt_dc_seq(raw, bad(0, 8, 64)); }));
    expect("leaf=0 par", throws_as<std::invalid_argument>([&] { bwtdc::bwt_dc_par(raw, bad(0, 8, 64)); }));
    expect("grain=0 seq", throws_as<std::invalid_argument>([&] { bwtdc::bwt_dc_seq(raw, bad(2, 0, 64)); }));
    expect("grain=0 par", throws_as<std::invalid_argument>([&] { bwtdc::bwt_dc_par(raw, bad(2, 0, 64)); }));
    {
        bwtdc::Params p = bad(2, 8, 64);
        p.blocks_per_thread = 0;
        expect("blocks_per_thread=0 par", throws_as<std::invalid_argument>([&] { bwtdc::bwt_dc_par(raw, p); }));
    }
    expect("task_cutoff<leaf par", throws_as<std::invalid_argument>([&] { bwtdc::bwt_dc_par(raw, bad(64, 8, 32)); }));
    expect("n=INT_MAX", throws_as<std::length_error>([] { bwtdc::validate_length(static_cast<std::size_t>(INT_MAX)); }));
    expect("n=INT_MAX-1 accepted", !throws_as<std::length_error>([] { bwtdc::validate_length(static_cast<std::size_t>(INT_MAX) - 1); }));
    return ok;
}

bool check_oracles_dc() {
    bool ok = true;
    const std::pair<std::string, std::string> cases[] = {
        {"bananas$", "sbnn$aaa"},
        {"mississippi$", "ipssm$pissii"},
    };
    // Small leaves force 0, 1 and 2+ merge levels on tiny inputs.
    for (int leaf : {2, 4, 64}) {
        for (const auto& [input, expected] : cases) {
            std::string raw = input.substr(0, input.size() - 1);  // strip '$'
            bwtdc::Params p;
            p.leaf = leaf;
            std::string got = bwtdc::bwt_dc_seq(raw, p);
            bool pass = got == expected;
            std::cout << "dc leaf=" << leaf << " " << input << " -> " << (pass ? "OK" : "FAIL") << "\n";
            ok = ok && pass;
        }
    }
    return ok;
}

bool check_edges_dc() {
    bool ok = true;
    // Edge shapes: empty, single char, repeats (rank-heavy), first-chunk '$'.
    for (const std::string input : {"$", "a$", "aaaa$", "ababab$", "abcd$"}) {
        std::string raw = input.substr(0, input.size() - 1);
        std::string want = bwtdc::bwt_naive(input);  // n tiny, naive is the oracle
        bwtdc::Params p;
        p.leaf = 2;  // force merges even here
        std::string got = bwtdc::bwt_dc_seq(raw, p);
        bool pass = got == want;
        std::cout << "edge " << input << " dc=" << got << " naive=" << want << " -> " << (pass ? "OK" : "FAIL") << "\n";
        ok = ok && pass;
    }
    return ok;
}

int cmd_check() {
    bool ok = true;
    const std::pair<std::string, std::string> cases[] = {
        {"bananas$", "sbnn$aaa"},
        {"mississippi$", "ipssm$pissii"},
    };
    for (const auto& [input, expected] : cases) {
        std::string got;
        try {
            got = bwtdc::bwt_naive(input);
        } catch (const std::exception& e) {
            std::cout << "check " << input << " threw: " << e.what() << " -> FAIL\n";
            ok = false;
            continue;
        }
        const bool pass = got == expected;
        std::cout << "check " << input << " got " << got << " want " << expected
                  << " -> " << (pass ? "OK" : "FAIL") << "\n";
        ok = ok && pass;
    }
    try {
        std::string big(5001, 'a');
        big += '$';
        (void)bwtdc::bwt_naive(big);
        std::cout << "check limit(n=5001) sorted -> FAIL (must refuse)\n";
        ok = false;
    } catch (const std::length_error&) {
        std::cout << "check limit(n=5001) refused -> OK\n";
    } catch (const std::exception& e) {
        std::cout << "check limit wrong error: " << e.what() << " -> FAIL\n";
        ok = false;
    }
    ok = check_oracles_dc() && ok;
    ok = check_edges_dc() && ok;
    ok = check_validation() && ok;
    ok = check_timings() && ok;
    ok = check_merge_grain() && ok;
    ok = check_inverse_oracle() && ok;
    ok = check_property_vs_naive() && ok;
    ok = check_par_determinism() && ok;
    std::cout << (ok ? "ALL OK\n" : "FAILURE\n");
    return ok ? 0 : 2;
}

std::string pseudo_text(std::size_t n, unsigned sigma, std::uint64_t seed) {
    const char* al = "ACGTNRYKMSWBDHV";
    std::mt19937_64 g(seed);
    std::string t(n, 'A');
    for (std::size_t i = 0; i < n; ++i) t[i] = al[g() % sigma];
    return t;
}

bool check_par_determinism() {
    // The sizes and cutoffs force many sibling merges to run concurrently; the
    // sequential D&C output is the reference, compared for every thread count.
    bwtdc::Params p;
    p.leaf = 1024;
    p.grain = 512;
    p.task_cutoff = 4096;
    std::vector<int> threads = {1, 2, 4, 8, 12};
#ifdef _OPENMP
    threads.push_back(omp_get_num_procs());
#endif
    std::sort(threads.begin(), threads.end());
    threads.erase(std::unique(threads.begin(), threads.end()), threads.end());

    const std::pair<std::string, std::string> cases[] = {
        {pseudo_text(1500000, 4, 7), "dna-1.5M"},
        {std::string(8000, 'a') + "bananas" + std::string(8000, 'a') + "ab", "repetitive-16K"},
    };
    bool ok = true;
    for (const auto& [raw, tag] : cases) {
        const std::string want = bwtdc::bwt_dc_seq(raw, p);
        for (int th : threads) {
            set_threads(th);
            int bad = 0;
            for (int rep = 0; rep < 3; ++rep) bad += bwtdc::bwt_dc_par(raw, p) != want;
            bwtdc::Params psm = p;
            psm.par_merge = false;
            bad += bwtdc::bwt_dc_par(raw, psm) != want;
            std::cout << "par th=" << th << " " << tag << " mismatches=" << bad << "/4 -> " << (bad == 0 ? "OK" : "FAIL") << std::endl;
            ok = ok && bad == 0;
        }
    }
    return ok;
}

std::string load_src(const std::string& spec, std::size_t nmax) {
    if (spec.rfind("gen:", 0) == 0) {
        std::size_t n = 0, sg = 4;
        std::sscanf(spec.c_str(), "gen:%zu:%zu", &n, &sg);
        if (sg == 0) sg = 4;
        const char* al = "ACGTNRYKMSWBDHV";
        std::mt19937_64 g(12345);
        std::string t(n, 'A');
        for (std::size_t i = 0; i < n; ++i) t[i] = al[g() % sg];
        return t;
    }
    FILE* f = std::fopen(spec.c_str(), "rb");
    if (!f) {
        std::perror("open");
        std::exit(1);
    }
    std::fseek(f, 0, SEEK_END);
    long sz = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    std::size_t take = static_cast<std::size_t>(sz);
    if (nmax != 0 && nmax < take) take = nmax;
    std::string t(take, '\0');
    if (std::fread(t.data(), 1, take, f) != take) {
        std::perror("read");
        std::exit(1);
    }
    std::fclose(f);
    return t;
}

// bwt run ALGO SRC [nmax] [leaf] [grain]; ALGO is dc, par (merge_par) or parsm (merge_seq in the parallel tree).
// stdout keeps one CSV line (algo,threads,n,leaf,grain,seconds); the phase breakdown goes to stderr.
int cmd_run(const std::string& algo, int argc, char** argv) {
    if (argc < 4) return usage();
    std::string spec = argv[3];
    std::size_t nmax = argc > 4 ? std::strtoull(argv[4], nullptr, 10) : 0;
    bwtdc::Params p;
    if (argc > 5) p.leaf = std::atoi(argv[5]);
    if (argc > 6) p.grain = std::atoi(argv[6]);
    p.task_cutoff = std::max(p.task_cutoff, p.leaf);
    p.par_merge = algo != "parsm";
    std::string raw = load_src(spec, nmax);  // load excluded from timing
    bwtdc::Timings tm;
    auto t0 = std::chrono::steady_clock::now();
    volatile std::size_t sink = (algo == "dc" ? bwtdc::bwt_dc_seq(raw, p, &tm) : bwtdc::bwt_dc_par(raw, p, &tm)).size();
    (void)sink;
    auto t1 = std::chrono::steady_clock::now();
    double sec = std::chrono::duration<double>(t1 - t0).count();
    std::printf("%s,%d,%zu,%d,%d,%.6f\n", algo.c_str(), algo == "dc" ? 0 : bwtdc::active_threads(), raw.size(), p.leaf, p.grain, sec);
    std::fprintf(stderr, "timing,%s,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n", algo.c_str(), tm.t_setup, tm.t_build, tm.t_finish, tm.t_leaf,
                 tm.t_merge, tm.t_root_merge);
    return 0;
}

#ifdef PROFILE
// bwt prof dc|par SRC [nmax] [leaf] [grain]: one PROF CSV line + one LEVEL line
// per tree level. Only present in the -DPROFILE build; the normal build has no
// such command and its output is unchanged.
int cmd_prof(int argc, char** argv) {
    if (argc < 4) return usage();
    const std::string algo = argv[2];
    if (algo != "dc" && algo != "par") return usage();
    const std::string spec = argv[3];
    std::size_t nmax = argc > 4 ? std::strtoull(argv[4], nullptr, 10) : 0;
    bwtdc::Params p;
    if (argc > 5) p.leaf = std::atoi(argv[5]);
    if (argc > 6) p.grain = std::atoi(argv[6]);
    p.task_cutoff = std::max(p.task_cutoff, p.leaf);
    p.par_merge = true;
    std::string raw = load_src(spec, nmax);  // load excluded from timing
    bwtdc::Timings tm;
    const auto t0 = std::chrono::steady_clock::now();
    std::string out = (algo == "dc") ? bwtdc::bwt_dc_seq(raw, p, &tm) : bwtdc::bwt_dc_par(raw, p, &tm);
    const auto t1 = std::chrono::steady_clock::now();
    const double total = std::chrono::duration<double>(t1 - t0).count();
    const std::size_t osz = out.size();
    const bwtdc::ProfileData& pd = bwtdc::g_prof_data;
    const int threads = (algo == "dc") ? 0 : bwtdc::active_threads();
    std::printf(
        "PROF,%s,%d,%zu,%d,%d,%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,"
        "%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%.6f\n",
        algo.c_str(), threads, osz, p.leaf, p.grain, p.task_cutoff, p.blocks_per_thread, total, tm.t_setup, tm.t_build,
        tm.t_finish, tm.t_leaf, tm.t_merge, pd.t_gap_setup, pd.t_gap_binsearch, pd.t_gap_extend, pd.t_gap_write,
        pd.n_leaves, pd.n_merges, pd.merges_gt_cutoff, pd.merges_le_cutoff, pd.cmp_calls, pd.cmp_chars,
        pd.cmp_max_chars, pd.bterm_evals, pd.bterm_true, pd.t_par_prefix);
    for (std::size_t l = 0; l < pd.levels.size(); ++l) {
        const bwtdc::ProfileData::LevelStat& L = pd.levels[l];
        const double avg = L.merges ? static_cast<double>(L.chars) / static_cast<double>(L.merges) : 0.0;
        const double pct = (tm.t_merge > 0.0) ? 100.0 * L.time / tm.t_merge : 0.0;
        std::printf("LEVEL,%s,%d,%zu,%lld,%.3f,%lld,%.6f,%.4f\n", algo.c_str(), threads, l, L.merges, avg, L.chars,
                    L.time, pct);
    }
    return 0;
}
#endif

int cmd_verify(int argc, char** argv) {
    // bwt verify SRC [nmax]: each algorithm's output must invert back to the input.
    if (argc < 3) return usage();
    const std::size_t nmax = argc > 3 ? std::strtoull(argv[3], nullptr, 10) : 0;
    const std::string raw = load_src(argv[2], nmax);
    bwtdc::Params p;
    bool ok = true;
    const auto report = [&](const char* algo, const std::string& out) {
        const bool pass = inverts_to(out, raw);
        std::cout << "verify " << algo << " n=" << raw.size() << " -> " << (pass ? "OK" : "FAIL") << std::endl;
        ok = ok && pass;
    };
    report("dc", bwtdc::bwt_dc_seq(raw, p));
    report("par", bwtdc::bwt_dc_par(raw, p));
    p.par_merge = false;
    report("parsm", bwtdc::bwt_dc_par(raw, p));
    return ok ? 0 : 2;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return usage();
    std::string mode = argv[1];
    if (mode == "check") return cmd_check();
    if (mode == "verify") return cmd_verify(argc, argv);
#ifdef PROFILE
    if (mode == "prof" && argc > 2) return cmd_prof(argc, argv);
#endif
    if (mode == "run" && argc > 2) {
        const std::string algo = argv[2];
        if (algo == "dc" || algo == "par" || algo == "parsm") return cmd_run(algo, argc, argv);
    }
    return usage();
}
