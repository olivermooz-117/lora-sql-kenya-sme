# LoRA Text-to-SQL for Kenyan SME Support  
**An Empirical Study of Rank, Learning Rate, and Data Scale**

CPU-friendly scaffold for fine-tuning a small open model (default: **Qwen2.5-0.5B-Instruct**) with LoRA on a narrow text-to-SQL task for a Kenyan retail / kiosk style schema. Designed to run on a **Lenovo ThinkPad X390 Yoga** (no discrete GPU).

The goal is research-style reporting: before/after scores on a held-out set + what happens when you change rank, learning rate and data size — including failures.

---

## Quick start (ThinkPad / CPU)

```bash
# 1. Create environment
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

# 2. Install PyTorch CPU first (recommended)
# Visit https://pytorch.org and pick the CPU wheel, or:
pip install torch --index-url https://download.pytorch.org/whl/cpu

# 3. Rest of the stack
pip install -r requirements.txt

# 4. Generate the SQLite DB + train / held-out splits (one script)
python data/prepare.py

# 5. Baselines: zero-shot and 5-shot
python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct \
  --out experiments/results/baseline.json
python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --few-shot 5 \
  --out experiments/results/fewshot5.json

# 6. Train one adapter (example)
python -m src.train --r 8 --lr 2e-4 --max-samples 250 --seed 42 --output adapters/r8_n250

# 7. Evaluate it on all three held-out sets
python -m src.evaluate --model adapters/r8_n250 \
  --out experiments/results/r8_n250.json
```

### Full ablation matrix (overnight / weekend)

```bash
chmod +x experiments/run_matrix.sh
./experiments/run_matrix.sh                 # seed 42 only
SEEDS="1 2 3" ./experiments/run_matrix.sh   # repeat each config per seed
# → produces experiments/results/summary.md
```

The default grid is 18 trainings per seed. The full-data size is read from
`train.json` at runtime, and benchmark-v2 outputs use separate `_bench2_` names
so older results are not overwritten. Time one run first and trim the grid if needed.

---

## Evaluation design

`data/prepare.py` builds three held-out sets, because templated synthetic data
can be passed by memorisation alone:

| File | Tests | Gold SQL seen in training? |
|------|-------|----------------------------|
| `held_out.json` | new phrasings, entities seen in training | often yes |
| `held_out_entity.json` | new phrasings **and** unseen counties, products, ids, thresholds | no |
| `held_out_novel.json` | 30 compositional cases (HAVING, correlated subqueries, CASE, scalar aggregates and date grouping) | no exact SQL overlap intended |

Report the entity and novel sets as the real generalisation numbers. The
paraphrase set mostly measures robustness to wording. Execution accuracy is
order-insensitive unless the gold query has `ORDER BY`, and the script
reports 95% Wilson intervals. Held-out gold queries never return empty
results. Training loss is computed on the SQL answer only (prompt tokens are
masked).

---

## Project layout

```
data/
  prepare.py          # builds sme.db, train.json and three held-out sets
  schema.sql
  raw/                # created at runtime
src/
  config.py           # defaults + ablation grid
  prompts.py
  train.py            # PEFT LoRA + transformers Trainer (answer-only loss)
  evaluate.py         # exact match + execution accuracy, per held-out set
experiments/
  run_matrix.sh       # rank × lr × data-size grid
  results/            # json + summary.md
scripts/
  summarize_results.py
```

---

## Hardware notes (X390 Yoga)

| Constraint              | Choice made in this scaffold                  |
|-------------------------|-----------------------------------------------|
| No discrete GPU         | Pure CPU, `device_map="cpu"`, float32         |
| 8–16 GB RAM             | Default model = **0.5B**; batch size = 1      |
| Training time           | Tiny data (100–full generated set), 3 epochs        |
| bitsandbytes / QLoRA    | Omitted – needs CUDA. Use classic LoRA        |

If you later get access to a GPU, you can switch to `Qwen2.5-1.5B-Instruct` and add `bitsandbytes` + 4-bit loading.

---

## What to report (research checklist)

1. **Baselines**: zero-shot and few-shot Execution Accuracy on all three held-out sets.
2. Best LoRA configuration and its scores.
3. Effect of **rank** (r=4 / 8 / 16) – look for overfitting on small data.
4. Effect of **learning rate** – high LR often increases parse failures.
5. Effect of **data size** (100 → 250 → full generated training set).
6. Failures: runs that got worse than baseline, unstable loss, OOM, etc.
7. Qualitative examples of wins and remaining error modes (wrong joins, Swahili questions, etc.).

The evaluation script already logs every prediction so you can inspect them.

---

## Model alternatives

```bash
# Slightly stronger but slower on CPU
python -m src.train --model Qwen/Qwen2.5-1.5B-Instruct ...

# If you have a recent enough transformers + enough RAM
python -m src.train --model meta-llama/Llama-3.2-1B-Instruct ...
```

---

## License & attribution

Synthetic data is generated on the fly; schema is original.  
Base models retain their original licenses (Qwen, Llama, etc.).

Report every run, including the ones that did worse than baseline or diverged. Use at least 3 seeds for the headline configurations; with ~80 examples per set, a difference of a few examples is within noise.