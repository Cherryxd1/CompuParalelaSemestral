// Usage:
//   bwt check                 -> validate naive BWT against fixed oracles
//   bwt help                  -> print this help
#include <iostream>
#include <string>

#include "bwt.hpp"

namespace {

int usage() {
    std::cout << "Usage:\n"
                 "  bwt check   validate naive BWT (bananas$, mississippi$, limit guard)\n"
                 "  bwt help    print this help\n";
    return 0;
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
    // Limit guard: 5001 chars + '$' must be refused, never sorted.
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
    std::cout << (ok ? "ALL OK\n" : "FAILURE\n");
    return ok ? 0 : 2;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return usage();
    std::string mode = argv[1];
    if (mode == "check") return cmd_check();
    return usage();
}
