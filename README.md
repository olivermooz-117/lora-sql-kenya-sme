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

# 4. Generate synthetic data + SQLite DB
python data/prepare.py

# 5. Baseline (zero-shot) evaluation
python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct \
  --out experiments/results/baseline.json

# 6. Train one adapter (example)
python -m src.train --r 8 --lr 2e-4 --max-samples 250 --output adapters/r8_n250

# 7. Evaluate the adapter
python -m src.evaluate --model adapters/r8_n250 \
  --out experiments/results/r8_n250.json
```

### Full ablation matrix (overnight / weekend)

```bash
chmod +x experiments/run_matrix.sh
./experiments/run_matrix.sh
# → produces experiments/results/summary.md
```

---

## Project layout

```
data/
  prepare.py          # generates train.json, held_out.json, sme.db
  schema.sql
  raw/                # created at runtime
src/
  config.py           # defaults + ablation grid
  prompts.py
  train.py            # PEFT LoRA + TRL SFTTrainer
  evaluate.py         # exact match + execution accuracy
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
| Training time           | Tiny data (100–400 examples), 3 epochs        |
| bitsandbytes / QLoRA    | Omitted – needs CUDA. Use classic LoRA        |

If you later get access to a GPU, you can switch to `Qwen2.5-1.5B-Instruct` and add `bitsandbytes` + 4-bit loading.

---

## What to report (research checklist)

1. **Baseline** zero-shot Exact Match & Execution Accuracy.
2. Best LoRA configuration and its scores.
3. Effect of **rank** (r=4 / 8 / 16) – look for overfitting on small data.
4. Effect of **learning rate** – high LR often increases parse failures.
5. Effect of **data size** (100 → 250 → 400).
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

Happy experimenting — and remember: documenting the runs that *didn’t* work is what makes it look like real research.