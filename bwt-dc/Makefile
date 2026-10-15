CXX ?= g++
CXXFLAGS = -O3 -march=native -std=c++17 -Wall -Wextra -fopenmp

bwt: src/main.cpp src/bwt.hpp src/bwt_dc.hpp
	$(CXX) $(CXXFLAGS) src/main.cpp -o bwt

check: bwt
	./bwt check

help:
	@echo "Targets: bwt, check, (T2) bwt_seq, (T3) bwt_par, (T4) bench"
