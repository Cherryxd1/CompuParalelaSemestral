CXX ?= g++
CXXFLAGS = -O3 -march=native -std=c++17 -Wall -Wextra -fopenmp

bwt: src/main.cpp src/bwt.hpp src/bwt_dc.hpp
	$(CXX) $(CXXFLAGS) src/main.cpp -o bwt

check: bwt
	./bwt check

bench: bwt
	./bench.sh

help:
	@echo "Targets: bwt, check, bench"
