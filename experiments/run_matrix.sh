#!/usr/bin/env bash
# Ablation matrix for rank / learning-rate / data-size.
#
# Usage:
#   ./experiments/run_matrix.sh                 # one seed (42)
#   SEEDS="1 2 3" ./experiments/run_matrix.sh   # repeat every config per seed
#   RANKS="8" LRS="0.0002" SIZES="250" SEEDS="1 2 3" ./experiments/run_matrix.sh  # one config
#
# TIME ONE RUN FIRST: the default grid is 18 trainings per seed on CPU.
# Trim RANKS/LRS/SIZES below (or run only the best config with several seeds).
#
# Steps: build data -> baseline + few-shot baseline -> train/evaluate grid
#        -> experiments/results/summary.md

set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p experiments/results adapters

RANKS=(${RANKS:-4 8 16})
LRS=(${LRS:-0.0001 0.0002})
BENCHMARK_TAG="${BENCHMARK_TAG:-bench2}"
SEEDS=(${SEEDS:-42})

echo ">>> Building benchmark ${BENCHMARK_TAG} data..."
python data/prepare.py
TRAIN_SIZE="$(python -c 'import json; print(len(json.load(open("data/raw/train.json", encoding="utf-8"))))')"
SIZES=(${SIZES:-100 250 $TRAIN_SIZE})
echo ">>> Training sizes: ${SIZES[*]} (full train set: ${TRAIN_SIZE})"

BASELINE="experiments/results/baseline_${BENCHMARK_TAG}.json"
FEWSHOT="experiments/results/fewshot5_${BENCHMARK_TAG}.json"
if [[ ! -f "$BASELINE" ]]; then
  echo ">>> Zero-shot baseline (${BENCHMARK_TAG})..."
  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --out "$BASELINE"
fi
if [[ ! -f "$FEWSHOT" ]]; then
  echo ">>> 5-shot baseline (${BENCHMARK_TAG})..."
  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --few-shot 5 --out "$FEWSHOT"
fi

for seed in "${SEEDS[@]}"; do
  for r in "${RANKS[@]}"; do
    for lr in "${LRS[@]}"; do
      for n in "${SIZES[@]}"; do
        name="r${r}_lr${lr}_n${n}_b${BENCHMARK_TAG}_s${seed}"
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
