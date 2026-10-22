#pragma once
// Divide-and-conquer BWT with gap-array merge (Hayashi & Taura 2013, skeleton).
// Cabecera "paraguas": reúne las tres partes para que main.cpp siga
// haciendo #include "bwt_dc.hpp" sin cambios.
//   bwt_common.hpp : parámetros, encode, Ctx, leaf_seq, rank/búsqueda
//   bwt_seq.hpp    : versión secuencial (bwt_dc_seq)
//   bwt_par.hpp    : versión paralela OpenMP (bwt_dc_par)
#include "bwt_common.hpp"
#include "bwt_seq.hpp"
#include "bwt_par.hpp"
