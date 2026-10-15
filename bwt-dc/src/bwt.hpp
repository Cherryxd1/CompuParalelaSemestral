#pragma once
// Naive BWT reference for small texts only (n <= 5000, including '$').
// Sorting is O(n^2 log n); never use it for dna-scale input.
#include <algorithm>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

namespace bwtdc {

constexpr std::size_t kNaiveLimit = 5001;  // text length including '$'

inline int cmp_suffix(const std::string& t, int a, int b) {
    std::size_t n = t.size();
    std::size_t len = n - static_cast<std::size_t>(a > b ? a : b);
    for (std::size_t i = 0; i < len; ++i) {
        unsigned char ca = static_cast<unsigned char>(t[static_cast<std::size_t>(a) + i]);
        unsigned char cb = static_cast<unsigned char>(t[static_cast<std::size_t>(b) + i]);
        if (ca != cb) return ca < cb ? -1 : 1;
    }
    return (n - static_cast<std::size_t>(a)) < (n - static_cast<std::size_t>(b)) ? -1 : 1;
}

inline std::string bwt_naive(const std::string& t) {
    if (t.empty() || t.back() != '$') throw std::invalid_argument("text must end with '$'");
    if (t.size() > kNaiveLimit) throw std::length_error("naive BWT limited to n <= 5000");
    const int n = static_cast<int>(t.size());
    std::vector<int> sa(static_cast<std::size_t>(n));
    std::iota(sa.begin(), sa.end(), 0);
    std::sort(sa.begin(), sa.end(),
              [&](int a, int b) { return cmp_suffix(t, a, b) < 0; });
    std::string out(static_cast<std::size_t>(n), '$');
    for (int i = 0; i < n; ++i) out[static_cast<std::size_t>(i)] = sa[i] == 0 ? t.back() : t[static_cast<std::size_t>(sa[i] - 1)];
    return out;
}

}  // namespace bwtdc
