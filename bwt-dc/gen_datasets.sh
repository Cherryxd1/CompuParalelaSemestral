#!/usr/bin/env bash
# Generate benchmark datasets of several sizes from the real DNA corpus.
# Usage: ./gen_datasets.sh [SRC]   (default: data/dna)
# Produces:
#   data/dna_10M   (10,000,000 bytes)  - small, fast iteration
#   data/dna_50M   (50,000,000 bytes)  - medium, fits in ~8 GB RAM
#   data/dna_full  (symlink to SRC)     - large, needs >=12 GB RAM in WSL
set -euo pipefail

SRC="${1:-data/dna}"
if [ ! -f "$SRC" ]; then
    echo "ERROR: source not found: $SRC" >&2
    exit 1
fi

cd "$(dirname "$0")"

gen() {
    local n="$1" out="$2"
    if [ -e "$out" ]; then
        echo "skip: $out already exists ($(wc -c < "$out") bytes)"
        return 0
    fi
    echo "generating $out (${n} bytes)..."
    head -c "$n" "$SRC" > "$out"
    echo "  -> $(wc -c < "$out") bytes written"
}

gen 10000000 data/dna_10M
gen 50000000 data/dna_50M

if [ ! -e data/dna_full ]; then
    ln -s "$(basename "$SRC")" data/dna_full
    echo "symlink: data/dna_full -> $(basename "$SRC")"
else
    echo "skip: data/dna_full already exists"
fi

echo "---"
ls -lh data/dna data/dna_10M data/dna_50M data/dna_full 2>/dev/null