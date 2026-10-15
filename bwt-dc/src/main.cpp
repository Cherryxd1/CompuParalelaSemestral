// Usage:
//   bwt check                 -> validate naive + sequential D&C (oracles, edges, limit)
//   bwt run dc SRC [nmax] [leaf] [grain] -> one CSV line (timing excludes load/encode)
//   bwt help                  -> print this help
// SRC is a file path or gen:N[:sigma] (deterministic synthetic text, seed 12345).
#include <chrono>
#include <cstdio>
#include <iostream>
#include <random>
#include <string>

#include "bwt.hpp"
#include "bwt_dc.hpp"

namespace {

int usage() {
    std::cout << "Usage:\n"
                 "  bwt check                           validate naive + sequential D&C\n"
                 "  bwt run dc SRC [nmax] [leaf] [grain]  one CSV line (load/encode excluded)\n"
                 "  bwt help                            print this help\n";
    return 0;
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
    std::cout << (ok ? "ALL OK\n" : "FAILURE\n");
    return ok ? 0 : 2;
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
    std::string raw = load_src(spec, nmax);  // load + encode excluded from timing
    auto t0 = std::chrono::steady_clock::now();
    volatile std::size_t sink = bwtdc::bwt_dc_seq(raw, p).size();
    (void)sink;
    auto t1 = std::chrono::steady_clock::now();
    double sec = std::chrono::duration<double>(t1 - t0).count();
    std::printf("dc,0,%zu,%d,%d,%.6f\n", raw.size(), p.leaf, p.grain, sec);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return usage();
    std::string mode = argv[1];
    if (mode == "check") return cmd_check();
    if (mode == "run" && argc > 2 && std::string(argv[2]) == "dc") return cmd_run_dc(argc, argv);
    return usage();
}
