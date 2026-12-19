#!/usr/bin/env python3
"""
Evaluate a base model or a LoRA adapter on one or more held-out sets.
Reports Exact Match, Execution Accuracy (with 95% Wilson intervals) and
parse/execution failures per split.

Usage:
  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --out experiments/results/baseline_bench2.json
  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --few-shot 5 --out experiments/results/fewshot5_bench2.json
  python -m src.evaluate --model adapters/r8_lr2e-4_n250_bbench2_s1 --out experiments/results/r8_lr2e-4_n250_bbench2_s1.json
"""

import argparse
import json
import math
import sqlite3
import sys
from collections import Counter
from itertools import permutations
from pathlib import Path

import sqlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.prompts import build_prompt

DB_PATH = "data/raw/sme.db"
DEFAULT_SPLITS = [
    "data/raw/held_out.json",
    "data/raw/held_out_entity.json",
    "data/raw/held_out_novel.json",
]


def get_db():
    """Read-only connection: generated SQL can never modify the database."""
    return sqlite3.connect(Path(DB_PATH).resolve().as_uri() + "?mode=ro", uri=True)


def extract_sql(text: str) -> str:
    """Pull the first SQL statement out of a model completion."""
    text = text.strip()
    if "```" in text:
        parts = text.split("```")
        text = parts[1] if len(parts) > 1 else parts[0]
        if text.lower().startswith("sql"):
            text = text[3:]
    statements = sqlparse.split(text.strip())
    first = statements[0].strip() if statements else text.strip()
    return first.rstrip(";").strip() + ";"


def execute_sql(conn, sql: str):
    """Return (rows, error). rows is None when the query is not a valid SELECT."""
    if not sql.lstrip().upper().startswith("SELECT"):
        return None, "not a SELECT"
    try:
        return conn.execute(sql).fetchall(), None
    except Exception as exc:  # sqlite3.Error and friends
        return None, str(exc)


def _norm_row(row):
    return tuple(round(v, 2) if isinstance(v, float) else v for v in row)


def results_match(gold_sql: str, gold_rows, pred_rows, ordered=None) -> bool:
    """Compare result sets.

    `ordered` comes from the dataset: row order counts only when the question
    asks for it. If a dataset record has no flag (older data), fall back to the
    old rule: ordered whenever the gold query has ORDER BY.
    """
    g = [_norm_row(r) for r in gold_rows]
    p = [_norm_row(r) for r in pred_rows]
    if ordered is None:
        ordered = "order by" in gold_sql.lower()
    if ordered:
        return g == p
    return Counter(g) == Counter(p)


def lenient_match(gold_rows, pred_rows, ordered=None, gold_sql: str = "") -> bool:
    """Secondary metric: strict match, OR the prediction returns extra columns.

    Passes if some choice of columns from the prediction (in any order, so also
    a plain reordering) gives exactly the gold result. This forgives e.g. `SELECT name, unit_price` for a
    gold `SELECT unit_price`, but never an incorrect set of rows. Strict
    execution accuracy stays the headline metric.
    """
    if results_match(gold_sql, gold_rows, pred_rows, ordered):
        return True
    if not gold_rows or not pred_rows or len(gold_rows) != len(pred_rows):
        return False
    gw, pw = len(gold_rows[0]), len(pred_rows[0])
    if pw < gw or pw > 8:
        return False
    for cols in permutations(range(pw), gw):
        projected = [tuple(row[c] for c in cols) for row in pred_rows]
        if results_match(gold_sql, gold_rows, projected, ordered):
            return True
    return False


def wilson(k: int, n: int, z: float = 1.96):
    """95% Wilson score interval for a proportion, in percent."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(100 * (centre - half), 1), round(100 * (centre + half), 1))


def load_model_and_tokenizer(model_path: str):
    """Load either a full model or a base model plus LoRA adapter."""
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    path = Path(model_path)
    kwargs = dict(dtype=torch.float32, device_map="cpu",
                  trust_remote_code=True, low_cpu_mem_usage=True)
    if (path / "adapter_config.json").exists():
        cfg = json.loads((path / "adapter_config.json").read_text())
        base_name = cfg.get("base_model_name_or_path", "Qwen/Qwen2.5-0.5B-Instruct")
        print(f"Loading base {base_name} + adapter from {model_path}")
        tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
        model = PeftModel.from_pretrained(
            AutoModelForCausalLM.from_pretrained(base_name, **kwargs), model_path)
    else:
        print(f"Loading full model: {model_path}")
        tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
        model = AutoModelForCausalLM.from_pretrained(model_path, **kwargs)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model.eval()
    return model, tokenizer


def pick_shots(train_file: str, k: int):
    """First training example of each family, up to k (deterministic)."""
    shots, seen = [], set()
    for ex in json.loads(Path(train_file).read_text(encoding="utf-8")):
        if ex["family"] not in seen:
            seen.add(ex["family"])
            shots.append(ex)
        if len(shots) == k:
            break
    return shots


def evaluate_split(model, tokenizer, conn, items, shots, max_new_tokens):
    import torch

    exact = exec_ok = lenient_ok = parse_fail = 0
    details = []
    for i, item in enumerate(items):
        question, gold_sql = item["question"], item["sql"].strip()
        inputs = tokenizer(build_prompt(question, shots), return_tensors="pt")
        with torch.no_grad():
            out = model.generate(
                **inputs, max_new_tokens=max_new_tokens, do_sample=False,
                temperature=None, top_p=None, top_k=None,
                pad_token_id=tokenizer.eos_token_id)
        gen = tokenizer.decode(out[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
        pred_sql = extract_sql(gen)

        is_exact = " ".join(pred_sql.lower().split()) == " ".join(gold_sql.lower().split())
        exact += is_exact
        gold_rows, _ = execute_sql(conn, gold_sql)
        pred_rows, err = execute_sql(conn, pred_sql)

        ordered = item.get("ordered")
        lenient = False
        if pred_rows is None:
            parse_fail += 1
            status = "PARSE_FAIL"
        elif results_match(gold_sql, gold_rows, pred_rows, ordered):
            exec_ok += 1
            lenient = True
            status = "EXEC_OK"
        else:
            status = "WRONG"
            lenient = lenient_match(gold_rows, pred_rows, ordered, gold_sql)
        lenient_ok += lenient
        if lenient and status == "WRONG":
            status = "WRONG_EXTRA_COLS"

        print(f"[{i + 1:03d}/{len(items)}] {status} | {question[:60]}")
        if status != "EXEC_OK":
            print(f"          Pred: {pred_sql[:100]}\n          Gold: {gold_sql[:100]}")
        details.append({
            "question": question, "family": item.get("family"),
            "template": item.get("template"),
            "gold_sql": gold_sql, "pred_sql": pred_sql,
            "exact": is_exact, "exec": status == "EXEC_OK",
            "exec_lenient": bool(lenient),
            "status": status, "error": err,
        })

    n = len(items)
    return {
        "n": n,
        "exact_match": exact,
        "exact_match_pct": round(100 * exact / n, 1),
        "execution_accuracy": exec_ok,
        "execution_accuracy_pct": round(100 * exec_ok / n, 1),
        "execution_accuracy_ci95": wilson(exec_ok, n),
        "execution_accuracy_lenient": lenient_ok,
        "execution_accuracy_lenient_pct": round(100 * lenient_ok / n, 1),
        "parse_failures": parse_fail,
        "parse_failures_pct": round(100 * parse_fail / n, 1),
        "details": details,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="Qwen/Qwen2.5-0.5B-Instruct")
    parser.add_argument("--held-out", nargs="+", default=DEFAULT_SPLITS,
                        help="one or more held-out JSON files")
    parser.add_argument("--few-shot", type=int, default=0,
                        help="prepend K training examples (baseline only)")
    parser.add_argument("--train-file", type=str, default="data/raw/train.json")
    parser.add_argument("--out", type=str, default=None)
    parser.add_argument("--max-new-tokens", type=int, default=128)
    args = parser.parse_args()

    model, tokenizer = load_model_and_tokenizer(args.model)
    shots = pick_shots(args.train_file, args.few_shot) if args.few_shot else []
    conn = get_db()

    results = {"model": args.model, "few_shot": args.few_shot, "splits": {}}
    for path in args.held_out:
        name = Path(path).stem
        items = json.loads(Path(path).read_text(encoding="utf-8"))
        print(f"\n=== {name}: {len(items)} examples ===")
        results["splits"][name] = evaluate_split(
            model, tokenizer, conn, items, shots, args.max_new_tokens)

    print("\n" + "=" * 60)
    print(f"Model: {args.model}  (few-shot={args.few_shot})")
    for name, r in results["splits"].items():
        lo, hi = r["execution_accuracy_ci95"]
        print(f"{name:20s} exec {r['execution_accuracy']}/{r['n']} "
              f"({r['execution_accuracy_pct']}%, 95% CI {lo}-{hi}) | "
              f"lenient {r['execution_accuracy_lenient_pct']}% | "
              f"exact {r['exact_match_pct']}% | parse-fail {r['parse_failures_pct']}%")
    print("=" * 60)

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(results, indent=2, ensure_ascii=False))
        print(f"Results written to {args.out}")
    return results


if __name__ == "__main__":
    main()
