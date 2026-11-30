#!/usr/bin/env python3
"""
Evaluate a base model or a LoRA adapter on the held-out set.
Reports Exact Match and Execution Accuracy.

Usage:
  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct
  python -m src.evaluate --model adapters/default
  python -m src.evaluate --model adapters/r8_lr2e4_n400 --out experiments/results/r8.json
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.prompts import build_prompt, SCHEMA_TEXT


def get_db():
    return sqlite3.connect("data/raw/sme.db")


def execute_sql(conn, sql: str):
    try:
        sql = sql.strip().rstrip(";") + ";"
        if not sql.upper().lstrip().startswith("SELECT"):
            return None
        cur = conn.cursor()
        cur.execute(sql)
        return cur.fetchall()
    except Exception:
        return None


def extract_sql(text: str) -> str:
    text = text.strip()
    if "```sql" in text:
        text = text.split("```sql")[1].split("```")[0]
    elif "```" in text:
        text = text.split("```")[1].split("```")[0]
    # take first statement
    text = text.split(";")[0].strip() + ";"
    return text


def load_model_and_tokenizer(model_path: str):
    """Load either a full model or a base+adapter."""
    path = Path(model_path)
    is_adapter = (path / "adapter_config.json").exists()

    if is_adapter:
        # Load base from adapter config then apply adapter
        import json as _json
        cfg = _json.loads((path / "adapter_config.json").read_text())
        base_name = cfg.get("base_model_name_or_path", "Qwen/Qwen2.5-0.5B-Instruct")
        print(f"Loading base {base_name} + adapter from {model_path}")
        tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
        base = AutoModelForCausalLM.from_pretrained(
            base_name,
            torch_dtype=torch.float32,
            device_map="cpu",
            trust_remote_code=True,
            low_cpu_mem_usage=True,
        )
        model = PeftModel.from_pretrained(base, model_path)
    else:
        print(f"Loading full model: {model_path}")
        tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
        model = AutoModelForCausalLM.from_pretrained(
            model_path,
            torch_dtype=torch.float32,
            device_map="cpu",
            trust_remote_code=True,
            low_cpu_mem_usage=True,
        )

    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model.eval()
    return model, tokenizer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="Qwen/Qwen2.5-0.5B-Instruct")
    parser.add_argument("--held-out", type=str, default="data/raw/held_out.json")
    parser.add_argument("--out", type=str, default=None, help="Optional JSON results path")
    parser.add_argument("--max-new-tokens", type=int, default=128)
    args = parser.parse_args()

    model, tokenizer = load_model_and_tokenizer(args.model)
    test_data = json.loads(Path(args.held_out).read_text(encoding="utf-8"))
    conn = get_db()

    exact, exec_ok, parse_fail = 0, 0, 0
    details = []

    print(f"\nEvaluating on {len(test_data)} held-out examples...\n")

    for i, item in enumerate(test_data):
        question = item["question"]
        gold_sql = item["sql"].strip()
        prompt = build_prompt(question)

        inputs = tokenizer(prompt, return_tensors="pt")
        with torch.no_grad():
            out = model.generate(
                **inputs,
                max_new_tokens=args.max_new_tokens,
                do_sample=False,
                temperature=None,
                pad_token_id=tokenizer.eos_token_id,
            )
        gen = tokenizer.decode(out[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
        pred_sql = extract_sql(gen)

        # Exact match (normalized)
        norm_pred = " ".join(pred_sql.lower().split())
        norm_gold = " ".join(gold_sql.lower().split())
        is_exact = norm_pred == norm_gold
        if is_exact:
            exact += 1

        pred_res = execute_sql(conn, pred_sql)
        gold_res = execute_sql(conn, gold_sql)

        is_exec = False
        if pred_res is None:
            parse_fail += 1
            status = "PARSE_FAIL"
        elif pred_res == gold_res:
            exec_ok += 1
            is_exec = True
            status = "EXEC_OK"
        else:
            status = "WRONG"

        print(f"[{i+1:02d}/{len(test_data)}] {status} | {question[:60]}...")
        if status != "EXEC_OK":
            print(f"         Pred: {pred_sql[:100]}")
            print(f"         Gold: {gold_sql[:100]}")

        details.append({
            "question": question,
            "gold_sql": gold_sql,
            "pred_sql": pred_sql,
            "exact": is_exact,
            "exec": is_exec,
            "status": status,
        })

    total = len(test_data)
    results = {
        "model": args.model,
        "n": total,
        "exact_match": exact,
        "exact_match_pct": round(100 * exact / total, 1),
        "execution_accuracy": exec_ok,
        "execution_accuracy_pct": round(100 * exec_ok / total, 1),
        "parse_failures": parse_fail,
        "parse_failures_pct": round(100 * parse_fail / total, 1),
        "details": details,
    }

    print("\n" + "=" * 50)
    print(f"Model                : {args.model}")
    print(f"Exact Match          : {exact}/{total} ({results['exact_match_pct']}%)")
    print(f"Execution Accuracy   : {exec_ok}/{total} ({results['execution_accuracy_pct']}%)")
    print(f"Parse Failures       : {parse_fail}/{total} ({results['parse_failures_pct']}%)")
    print("=" * 50)

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        # save without full details if you want smaller files; keep them for research
        Path(args.out).write_text(json.dumps(results, indent=2, ensure_ascii=False))
        print(f"Results written to {args.out}")

    return results


if __name__ == "__main__":
    main()