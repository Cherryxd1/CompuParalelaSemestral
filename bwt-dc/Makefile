CXX ?= g++
CXXFLAGS = -O3 -march=native -std=c++17 -Wall -Wextra -fopenmp -Isrc
HEADERS = src/bwt.hpp src/bwt_common.hpp src/bwt_seq.hpp src/bwt_par.hpp src/bwt_dc.hpp

bwt: src/main.cpp $(HEADERS)
	$(CXX) $(CXXFLAGS) src/main.cpp -o bwt

check: bwt
	./bwt check

bench: bwt
	./bench.sh

help:
	@echo "Targets: bwt, check, bench"
