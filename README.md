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
  --out experiments/results/baseline_bench2.json
python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --few-shot 5 \
  --out experiments/results/fewshot5_bench2.json

# 6. Train one adapter (name = r<rank>_lr<lr>_n<size>_b<benchmark>_s<seed>)
python -m src.train --r 8 --lr 2e-4 --max-samples 250 --seed 1 \
  --output adapters/r8_lr2e-4_n250_bbench2_s1

# 7. Evaluate it on all three held-out sets
python -m src.evaluate --model adapters/r8_lr2e-4_n250_bbench2_s1 \
  --out experiments/results/r8_lr2e-4_n250_bbench2_s1.json

# 8. Summary table + per-phrasing breakdown
python scripts/summarize_results.py
python scripts/breakdown.py experiments/results/r8_lr2e-4_n250_bbench2_s1.json \
  --out experiments/results/breakdown_r8_s1.md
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
order-insensitive unless the question asks for an order (`ordered` flag in
the data), and the script reports 95% Wilson intervals. Strict execution
accuracy is the headline metric; a lenient variant that also accepts extra or
reordered columns is reported next to it. Examples that differ only by entity
pass or fail together, so use `scripts/breakdown.py` for per-phrasing results
and macro accuracy over phrasings. Held-out gold queries never return empty
results. Training loss is computed on the SQL answer only (prompt tokens are
masked).

---

## Results so far (benchmark v2, 3 seeds)

Execution accuracy, strict. Base model Qwen2.5-0.5B-Instruct, LoRA r=8,
lr 2e-4, 250 training examples, 3 epochs. Adapter columns are mean +/- sample
SD over seeds 1, 2 and 3 (baselines are deterministic, single run).

| Split | Zero-shot | 5-shot | LoRA adapter (3 seeds) | Per seed |
|-------|-----------|--------|------------------------|----------|
| Paraphrase (82) | 32.9% | 45.1% | **75.2 +/- 3.1%** | 75.6, 78.0, 72.0 |
| Unseen entities (92) | 27.2% | 58.7% | **83.0 +/- 0.6%** | 82.6, 82.6, 83.7 |
| Compositional (30) | 20.0% | 13.3% | **15.6 +/- 3.8%** | 13.3, 20.0, 13.3 |

- LoRA clearly helps on templated questions: about +30 points over 5-shot on
  paraphrases and +24 on unseen entities. The seed spread (a few points) is far
  smaller than that gap.
- It does not help on compositional SQL (HAVING, NOT EXISTS, subqueries, date
  grouping): 15.6% vs 13.3% for 5-shot, indistinguishable at n=30 (95% CIs
  overlap heavily). 33-50% of its compositional predictions are invalid SQL.
  Seeds 2 and 3 pass the same four simple queries.
- Failures concentrate in a few unseen phrasings, not in unseen entities. Each
  query family has only 2-3 training phrasings, and the paraphrase set uses one
  further phrasing per family, so the paraphrase score effectively rests on
  about 14 phrasings. "Which items were included in order N?" passes 0/18, 0/18
  and 4/18 for the adapter across seeds (5-shot: 18/18), while "Show order
  details for order N" passes 12/12. "Ni idadi gani ya vipande ... vilivyobaki
  stoo?" fails for every model, including 5-shot. "Nipe bei ya X" often adds an
  extra `name` column (lenient scoring recovers it). "How much have customers
  in X spent?" varies by seed (6/6, 5/6, 1/6).
- Next experiment: more training phrasings per family with the held-out sets
  untouched, to test whether the paraphrase gap closes.
- Per-phrasing tables: `experiments/results/breakdown_*.md`.
- Superseded benchmark-v1 results are kept in `experiments/archive/legacy_v1/`.

---

## Project layout

```
data/
  prepare.py          # builds sme.db, train.json and three held-out sets
  schema.sql
  raw/                # created at runtime
src/
  config.py           # training defaults
  prompts.py
  train.py            # PEFT LoRA + transformers Trainer (answer-only loss)
  evaluate.py         # exact match + execution accuracy, per held-out set
experiments/
  run_matrix.sh       # rank × lr × data-size grid
  results/            # per-run json, summary.md, breakdown_*.md
  archive/            # superseded benchmark-v1 results
scripts/
  summarize_results.py  # table across runs and seeds
  breakdown.py          # per-phrasing strict/lenient breakdown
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