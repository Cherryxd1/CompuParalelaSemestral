// Usage:
//   bwt check                 -> validate naive + sequential D&C + par determinism
//   bwt run dc SRC [nmax] [leaf] [grain]  -> one CSV line (sequential path)
//   bwt run par SRC [nmax] [leaf] [grain] -> one CSV line (OpenMP path)
//   bwt help                  -> print this help
// SRC is a file path or gen:N[:sigma] (deterministic synthetic text, seed 12345).
#include <chrono>
#include <cstdio>
#include <iostream>
#include <random>
#include <string>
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
                 "  bwt help                            print this help\n";
    return 0;
}

void set_threads(int n) {
#ifdef _OPENMP
    omp_set_num_threads(n);
#else
    (void)n;
#endif
}

bool check_par_determinism();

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
    ok = check_par_determinism() && ok;
    std::cout << (ok ? "ALL OK\n" : "FAILURE\n");
    return ok ? 0 : 2;
}

bool check_par_determinism() {
    // Same output from seq and par paths at 1 and 4 threads (bit-for-bit).
    // Includes a repetitive input to hammer atomic gap cells and bterm paths.
    bool ok = true;
    bwtdc::Params p;
    p.leaf = 1024;
    p.grain = 512;
    const std::string reps = std::string(8000, 'a') + std::string("bananas") + std::string(8000, 'a');
    const std::pair<std::string, std::string> cases[] = {
        {"bananas", "bananas"},
        {"mississippi", "mississippi"},
        {reps, "repetitive-a"},
    };
    for (const auto& [raw, tag] : cases) {
        std::string want = bwtdc::bwt_dc_seq(raw, p);
        for (int th : {1, 4}) {
            set_threads(th);
            std::string got = bwtdc::bwt_dc_par(raw, p);
            bool pass = got == want;
            std::cout << "par th=" << th << " " << tag << " -> " << (pass ? "OK" : "FAIL") << "\n";
            ok = ok && pass;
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

int cmd_run_dc(int argc, char** argv) {
    // bwt run dc SRC [nmax] [leaf] [grain]
    if (argc < 4) return usage();
    std::string spec = argv[3];
    std::size_t nmax = argc > 4 ? std::strtoull(argv[4], nullptr, 10) : 0;
    bwtdc::Params p;
    if (argc > 5) p.leaf = std::atoi(argv[5]);
    if (argc > 6) p.grain = std::atoi(argv[6]);
    std::string raw = load_src(spec, nmax);  // load excluded from timing
    auto t0 = std::chrono::steady_clock::now();
    volatile std::size_t sink = bwtdc::bwt_dc_seq(raw, p).size();
    (void)sink;
    auto t1 = std::chrono::steady_clock::now();
    double sec = std::chrono::duration<double>(t1 - t0).count();
    std::printf("dc,0,%zu,%d,%d,%.6f\n", raw.size(), p.leaf, p.grain, sec);
    return 0;
}

int cmd_run_par(int argc, char** argv) {
    // bwt run par SRC [nmax] [leaf] [grain]
    if (argc < 4) return usage();
    std::string spec = argv[3];
    std::size_t nmax = argc > 4 ? std::strtoull(argv[4], nullptr, 10) : 0;
    bwtdc::Params p;
    if (argc > 5) p.leaf = std::atoi(argv[5]);
    if (argc > 6) p.grain = std::atoi(argv[6]);
    std::string raw = load_src(spec, nmax);  // load excluded from timing
    auto t0 = std::chrono::steady_clock::now();
    volatile std::size_t sink = bwtdc::bwt_dc_par(raw, p).size();
    (void)sink;
    auto t1 = std::chrono::steady_clock::now();
    double sec = std::chrono::duration<double>(t1 - t0).count();
    std::printf("par,%d,%zu,%d,%d,%.6f\n", bwtdc::active_threads(), raw.size(), p.leaf, p.grain, sec);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return usage();
    std::string mode = argv[1];
    if (mode == "check") return cmd_check();
    if (mode == "run" && argc > 2 && std::string(argv[2]) == "dc") return cmd_run_dc(argc, argv);
    if (mode == "run" && argc > 2 && std::string(argv[2]) == "par") return cmd_run_par(argc, argv);
    return usage();
}
