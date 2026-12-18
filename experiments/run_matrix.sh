#!/usr/bin/env bash
# Ablation matrix for rank / learning-rate / data-size.
#
# Usage:
#   ./experiments/run_matrix.sh                 # one seed (42)
#   SEEDS="1 2 3" ./experiments/run_matrix.sh   # repeat every config per seed
#
# TIME ONE RUN FIRST: the default grid is 18 trainings per seed on CPU.
# Trim RANKS/LRS/SIZES below (or run only the best config with several seeds).
#
# Steps: build data -> baseline + few-shot baseline -> train/evaluate grid
#        -> experiments/results/summary.md

set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p experiments/results adapters

RANKS=(4 8 16)
LRS=(0.0001 0.0002)
SIZES=(100 250 366)          # 366 = all training examples
SEEDS=(${SEEDS:-42})

echo ">>> Building data (always regenerated: it is deterministic)..."
python data/prepare.py

if [[ ! -f experiments/results/baseline.json ]]; then
  echo ">>> Zero-shot baseline..."
  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct \
    --out experiments/results/baseline.json
fi
if [[ ! -f experiments/results/fewshot5.json ]]; then
  echo ">>> 5-shot baseline..."
  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --few-shot 5 \
    --out experiments/results/fewshot5.json
fi

for seed in "${SEEDS[@]}"; do
  for r in "${RANKS[@]}"; do
    for lr in "${LRS[@]}"; do
      for n in "${SIZES[@]}"; do
        name="r${r}_lr${lr}_n${n}_s${seed}"
        outdir="adapters/${name}"
        result="experiments/results/${name}.json"

        if [[ -f "$result" ]]; then
          echo ">>> Skipping $name (already evaluated)"
          continue
        fi

        echo -e "\n============================================================"
        echo ">>> Training $name"
        echo "============================================================"
        python -m src.train --r "$r" --lr "$lr" --max-samples "$n" \
          --epochs 3 --seed "$seed" --output "$outdir"

        echo ">>> Evaluating $name"
        python -m src.evaluate --model "$outdir" --out "$result"
      done
    done
  done
done

echo -e "\n>>> Writing summary..."
python scripts/summarize_results.py
echo "Done. See experiments/results/summary.md"
