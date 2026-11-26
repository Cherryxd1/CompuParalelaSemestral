CXX ?= g++
CXXFLAGS = -O3 -march=native -std=c++17 -Wall -Wextra -fopenmp -Isrc
HEADERS = src/bwt.hpp src/bwt_common.hpp src/bwt_seq.hpp src/bwt_par.hpp src/bwt_dc.hpp

bwt: src/main.cpp $(HEADERS)
	$(CXX) $(CXXFLAGS) src/main.cpp -o bwt

# Profiling build: same flags plus -DPROFILE. All new instrumentation is guarded
# by that macro, so the `bwt` target above is byte-for-byte the normal algorithm.
bwt_prof: src/main.cpp $(HEADERS)
	$(CXX) $(CXXFLAGS) -DPROFILE src/main.cpp -o bwt_prof

check: bwt
	./bwt check

# ASan + UBSan over the full check; any report aborts the run.
bwt_asan: src/main.cpp $(HEADERS)
	$(CXX) -O1 -g -std=c++17 -Wall -Wextra -fopenmp -Isrc -fsanitize=address,undefined -fno-sanitize-recover=all src/main.cpp -o bwt_asan

check-asan: bwt_asan
	./bwt_asan check 2>&1 | tee asan_entrega2.log
	! grep -qE 'ERROR: AddressSanitizer|runtime error' asan_entrega2.log

bench_merge: src/bench_merge.cpp $(HEADERS)
	$(CXX) $(CXXFLAGS) src/bench_merge.cpp -o bench_merge

# Small run; bench_merge exits non-zero if merge_par differs from merge_seq.
check-bench: bench_merge
	./bench_merge --sizes 20000,200000 --threads 1,2,4,12 --reps 2 > /dev/null

bench: bwt
	./bench.sh

help:
	@echo "Targets: bwt, check, check-asan, bench_merge, check-bench, bench"
