// Measures the cost of the steady_clock timer used by the instrumentation.
// Reports ns per single now_s() call and ns per (before, after) pair, after
// subtracting the empty-loop baseline.
#include <chrono>
#include <cstdio>
#include <cstdlib>

static inline double now_s() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

int main(int argc, char** argv) {
    const long N = argc > 1 ? std::atol(argv[1]) : 10000000L;
    volatile double sink = 0.0;
    double acc = 0.0;

    // Baseline: empty loop with one volatile add.
    auto t0 = std::chrono::steady_clock::now();
    for (long i = 0; i < N; ++i) sink = sink + 1.0;
    auto t1 = std::chrono::steady_clock::now();
    const double base = std::chrono::duration<double>(t1 - t0).count();

    // One now_s() per iteration.
    t0 = std::chrono::steady_clock::now();
    for (long i = 0; i < N; ++i) acc += now_s();
    t1 = std::chrono::steady_clock::now();
    const double one = std::chrono::duration<double>(t1 - t0).count();

    // Two now_s() per iteration (a phase pair).
    t0 = std::chrono::steady_clock::now();
    for (long i = 0; i < N; ++i) {
        const double a = now_s();
        const double b = now_s();
        acc += (b - a);
    }
    t1 = std::chrono::steady_clock::now();
    const double pair = std::chrono::duration<double>(t1 - t0).count();

    sink = sink + acc;  // keep acc alive
    const double per_iter = base / static_cast<double>(N) * 1e9;
    const double per_call = (one / static_cast<double>(N)) * 1e9 - per_iter;
    const double per_pair = (pair / static_cast<double>(N)) * 1e9 - per_iter;
    std::printf("N=%ld\n", N);
    std::printf("baseline_ns_per_iter,%.3f\n", per_iter);
    std::printf("one_call_ns,%.3f\n", per_call);
    std::printf("pair_ns,%.3f\n", per_pair);
    std::printf("one_call_total_s,%.6f\n", one);
    std::printf("pair_total_s,%.6f\n", pair);
    return 0;
}
