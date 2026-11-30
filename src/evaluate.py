import json
import sqlite3
import torch
import argparse
from transformers import AutoModelForCausalLM, AutoTokenizer

def get_db_connection():
    return sqlite3.connect("data/raw/sme.db")

def execute_sql(conn, sql):
    try:
        cursor = conn.cursor()
        if not sql.strip().upper().startswith("SELECT"):
            return None
        cursor.execute(sql)
        return cursor.fetchall()
    except Exception:
        return None

def main(model_path):
    print(f"Loading model: {model_path}")
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        torch_dtype=torch.float32,
        device_map="cpu",
        low_cpu_mem_usage=True,
    )
    model.eval()
    
    with open("data/raw/held_out.json", "r") as f:
        test_data = json.load(f)
        
    conn = get_db_connection()
    exact_matches = 0
    exec_matches = 0
    parse_failures = 0
    
    schema_context = "Tables: customers(id, name, phone, county), products(id, name, unit_price, stock_quantity), orders(id, customer_id, order_date, total_amount), order_items(id, order_id, product_id, quantity, unit_price)"
    
    for i, item in enumerate(test_data):
        print(f"[{i+1}/{len(test_data)}] {item['question']}")
        prompt = f"<|im_start|>system\nYou are a SQL expert. Write a SQLite query for the following schema:\n{schema_context}<|im_end|>\n<|im_start|>user\n{item['question']}<|im_end|>\n<|im_start|>assistant\n"
        
        inputs = tokenizer(prompt, return_tensors="pt")
        
        with torch.no_grad():
            outputs = model.generate(
                **inputs, 
                max_new_tokens=128, 
                temperature=0.0, 
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        
        generated_text = tokenizer.decode(outputs[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
        pred_sql = generated_text.strip()
        if "```sql" in pred_sql:
            pred_sql = pred_sql.split("```sql")[1].split("```")[0].strip()
        elif "```" in pred_sql:
            pred_sql = pred_sql.split("```")[1].strip()
        
        pred_sql = pred_sql.split(";")[0].strip() + ";"
        
        print(f"  Pred: {pred_sql[:120]}")
            
        norm_pred = " ".join(pred_sql.lower().split())
        norm_gold = " ".join(item['sql'].lower().split())
        if norm_pred == norm_gold:
            exact_matches += 1
            
        pred_res = execute_sql(conn, pred_sql)
        gold_res = execute_sql(conn, item['sql'])
        
        if pred_res is None:
            parse_failures += 1
            print(f"  ❌ Parse fail")
        elif pred_res == gold_res:
            exec_matches += 1
            print(f"  ✅ Exec match")
        else:
            print(f"  ❌ Wrong result. Got {pred_res}, expected {gold_res}")

    total = len(test_data)
    print("\n--- BASELINE RESULTS ---")
    print(f"Total Examples: {total}")
    print(f"Exact Match: {exact_matches}/{total} ({exact_matches/max(total,1)*100:.1f}%)")
    print(f"Execution Accuracy: {exec_matches}/{total} ({exec_matches/max(total,1)*100:.1f}%)")
    print(f"Parse Failures: {parse_failures}/{total} ({parse_failures/max(total,1)*100:.1f}%)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="Qwen/Qwen2.5-1.5B-Instruct")
    args = parser.parse_args()
    main(args.model)
