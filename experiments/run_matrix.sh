#!/usr/bin/env bash
# Ablation matrix for rank / learning-rate / data-size.
# Designed for overnight or weekend runs on a CPU laptop.
#
# Usage:
#   chmod +x experiments/run_matrix.sh
#   ./experiments/run_matrix.sh
#
# It will:
#   1. Evaluate the base model once (before)
#   2. Train a small grid of LoRA adapters
#   3. Evaluate each adapter
#   4. Write summary to experiments/results/summary.md

set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p experiments/results adapters

echo ">>> Generating data if needed..."
if [[ ! -f data/raw/train.json ]]; then
  python data/prepare.py
fi

echo ">>> Baseline evaluation (base model)..."
python -m src.evaluate \
  --model Qwen/Qwen2.5-0.5B-Instruct \
  --out experiments/results/baseline.json

# Small grid – keep it modest for CPU
RANKS=(4 8 16)
LRS=(0.0001 0.0002)
SIZES=(100 250 400)

for r in "${RANKS[@]}"; do
  for lr in "${LRS[@]}"; do
    for n in "${SIZES[@]}"; do
      name="r${r}_lr${lr}_n${n}"
      outdir="adapters/${name}"
      result="experiments/results/${name}.json"

      if [[ -f "$result" ]]; then
        echo ">>> Skipping $name (already evaluated)"
        continue
      fi

      echo ""
      echo "============================================================"
      echo ">>> Training $name"
      echo "============================================================"
      python -m src.train \
        --r "$r" \
        --lr "$lr" \
        --max-samples "$n" \
        --epochs 3 \
        --output "$outdir"

      echo ">>> Evaluating $name"
      python -m src.evaluate \
        --model "$outdir" \
        --out "$result"
    done
  done
done

echo ""
echo ">>> Writing summary..."
python scripts/summarize_results.py

echo "Done. See experiments/results/summary.md"