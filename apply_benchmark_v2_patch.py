#!/usr/bin/env python3
"""Apply the Kenyan SME text-to-SQL benchmark-v2 source patch.

Run from the repository root:
    python apply_benchmark_v2_patch.py

The script edits source/configuration only. It does NOT regenerate data, train a
model, evaluate adapters, or delete existing results. Original files are saved
as *.bak.benchmark-v2 before the first modification.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()


def read_text(relative: str) -> str:
    path = ROOT / relative
    if not path.is_file():
        raise SystemExit(f"PATCH ABORTED: required file not found: {relative}")
    return path.read_text(encoding="utf-8")


def replace_once(content: str, old: str, new: str, label: str) -> str:
    count = content.count(old)
    if count != 1:
        raise SystemExit(
            f"PATCH ABORTED: {label}: expected exactly one source match, found {count}"
        )
    return content.replace(old, new, 1)


def replace_region(content: str, start: str, end: str, replacement: str, label: str) -> str:
    start_at = content.find(start)
    if start_at < 0:
        raise SystemExit(f"PATCH ABORTED: {label}: start marker not found")
    end_at = len(content) if not end else content.find(end, start_at + len(start))
    if end_at < 0:
        raise SystemExit(f"PATCH ABORTED: {label}: end marker not found")
    return content[:start_at] + replacement.rstrip() + content[end_at:]


def stage_file(relative: str, new_content: str, staged: dict[str, str]) -> None:
    old_content = read_text(relative)
    if old_content == new_content:
        print(f"[UNCHANGED] {relative}")
        return
    staged[relative] = new_content


NOVEL_BLOCK = r'''# Compositional SQL holdout: patterns not represented in the training templates.
# This is deliberately larger than the original 10-row set. It tests combinations
# such as HAVING, correlated subqueries, CASE, scalar aggregates and date grouping.
NOVEL_QUERIES = [
    ("Which counties have more than three customers?",
     "SELECT county, COUNT(*) AS customer_count FROM customers GROUP BY county HAVING COUNT(*) > 3;"),
    ("Show total sales revenue for each county.",
     "SELECT c.county, SUM(o.total_amount) AS revenue FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.county ORDER BY revenue DESC;"),
    ("What is the total quantity of Ugali flour 2kg that has been sold?",
     "SELECT SUM(oi.quantity) FROM order_items oi JOIN products p ON p.id = oi.product_id WHERE p.name = 'Ugali flour 2kg';"),
    ("Which customers have never placed an order?",
     "SELECT c.id, c.name FROM customers c WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id);"),
    ("What is the average price of products with fewer than 30 units in stock?",
     "SELECT AVG(unit_price) FROM products WHERE stock_quantity < 30;"),
    ("List the three customers with the highest total order spend.",
     "SELECT c.name, SUM(o.total_amount) AS total_spend FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.id, c.name ORDER BY total_spend DESC LIMIT 3;"),
    ("How many different products have been sold?",
     "SELECT COUNT(DISTINCT product_id) FROM order_items;"),
    ("Which products have never appeared in an order?",
     "SELECT p.name FROM products p WHERE NOT EXISTS (SELECT 1 FROM order_items oi WHERE oi.product_id = p.id);"),
    ("Calculate revenue from orders placed before July 2025.",
     "SELECT SUM(total_amount) FROM orders WHERE order_date < '2025-07-01';"),
    ("For every product, show the quantity sold, including products never sold.",
     "SELECT p.name, COALESCE(SUM(oi.quantity), 0) AS quantity_sold FROM products p LEFT JOIN order_items oi ON oi.product_id = p.id GROUP BY p.id, p.name ORDER BY quantity_sold DESC;"),
    ("How many orders are above the average order value?",
     "SELECT COUNT(*) FROM orders WHERE total_amount > (SELECT AVG(total_amount) FROM orders);"),
    ("Which products cost more than the average product price?",
     "SELECT name, unit_price FROM products WHERE unit_price > (SELECT AVG(unit_price) FROM products) ORDER BY unit_price DESC;"),
    ("Show monthly revenue from orders, from earliest to latest month.",
     "SELECT strftime('%Y-%m', order_date) AS order_month, SUM(total_amount) AS revenue FROM orders GROUP BY order_month ORDER BY order_month;"),
    ("Which customers have placed more than one order?",
     "SELECT c.id, c.name, COUNT(o.id) AS order_count FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.id, c.name HAVING COUNT(o.id) > 1 ORDER BY order_count DESC;"),
    ("How many orders contain at least two different products?",
     "SELECT COUNT(*) FROM (SELECT order_id FROM order_items GROUP BY order_id HAVING COUNT(DISTINCT product_id) >= 2);"),
    ("Classify products by stock level as low, medium or high and count each group.",
     "SELECT CASE WHEN stock_quantity < 20 THEN 'low' WHEN stock_quantity < 50 THEN 'medium' ELSE 'high' END AS stock_band, COUNT(*) AS product_count FROM products GROUP BY stock_band ORDER BY stock_band;"),
    ("What is the total value of the stock currently held across all products?",
     "SELECT SUM(unit_price * stock_quantity) AS inventory_value FROM products;"),
    ("Which products have appeared in at least two different orders?",
     "SELECT p.name, COUNT(DISTINCT oi.order_id) AS order_count FROM products p JOIN order_items oi ON oi.product_id = p.id GROUP BY p.id, p.name HAVING COUNT(DISTINCT oi.order_id) >= 2 ORDER BY order_count DESC;"),
    ("How many products are both low in stock and priced above the average price?",
     "SELECT COUNT(*) FROM products WHERE stock_quantity < 30 AND unit_price > (SELECT AVG(unit_price) FROM products);"),
    ("What is the average total spend per customer who has placed an order?",
     "SELECT AVG(customer_spend) FROM (SELECT customer_id, SUM(total_amount) AS customer_spend FROM orders GROUP BY customer_id);"),
    ("Which orders have line-item values adding up to more than 500 shillings?",
     "SELECT oi.order_id, SUM(oi.quantity * oi.unit_price) AS line_total FROM order_items oi GROUP BY oi.order_id HAVING SUM(oi.quantity * oi.unit_price) > 500 ORDER BY line_total DESC;"),
    ("How many customers have made purchases in at least two different months?",
     "SELECT COUNT(*) FROM (SELECT customer_id FROM orders GROUP BY customer_id HAVING COUNT(DISTINCT strftime('%Y-%m', order_date)) >= 2);"),
    ("Show the number of orders and total revenue for each month.",
     "SELECT strftime('%Y-%m', order_date) AS order_month, COUNT(*) AS order_count, SUM(total_amount) AS revenue FROM orders GROUP BY order_month ORDER BY order_month;"),
    ("Which customers have spent more than the average spend per customer?",
     "SELECT c.name, SUM(o.total_amount) AS customer_spend FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.id, c.name HAVING SUM(o.total_amount) > (SELECT AVG(customer_spend) FROM (SELECT SUM(total_amount) AS customer_spend FROM orders GROUP BY customer_id)) ORDER BY customer_spend DESC;"),
    ("Show the five products that generated the most sales revenue.",
     "SELECT p.name, SUM(oi.quantity * oi.unit_price) AS product_revenue FROM products p JOIN order_items oi ON oi.product_id = p.id GROUP BY p.id, p.name ORDER BY product_revenue DESC LIMIT 5;"),
    ("How many customers have not made any purchases?",
     "SELECT COUNT(*) FROM customers c WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id);"),
    ("How many products have not been sold at all?",
     "SELECT COUNT(*) FROM products p WHERE NOT EXISTS (SELECT 1 FROM order_items oi WHERE oi.product_id = p.id);"),
    ("For each county, compare customer count with total order revenue.",
     "SELECT c.county, COUNT(DISTINCT c.id) AS customer_count, COALESCE(SUM(o.total_amount), 0) AS revenue FROM customers c LEFT JOIN orders o ON o.customer_id = c.id GROUP BY c.county ORDER BY revenue DESC;"),
    ("Which orders contain at least one line item with a quantity of four or more?",
     "SELECT o.id, o.total_amount FROM orders o WHERE EXISTS (SELECT 1 FROM order_items oi WHERE oi.order_id = o.id AND oi.quantity >= 4) ORDER BY o.id;"),
    ("What is the average number of different products per order?",
     "SELECT AVG(product_count) FROM (SELECT order_id, COUNT(DISTINCT product_id) AS product_count FROM order_items GROUP BY order_id);"),
]'''

NEW_MAIN = r'''def validate_gold_examples(records_by_split: dict[str, list[dict]]) -> dict:
    """Execute every gold query against a read-only DB and reject empty results."""
    uri = DB.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    checked = 0
    try:
        for split_name, records in records_by_split.items():
            for index, record in enumerate(records, 1):
                sql = record["sql"].strip()
                if not sql.upper().startswith("SELECT"):
                    raise ValueError(
                        f"{split_name}[{index}] is not a SELECT query: {sql}"
                    )
                try:
                    rows = conn.execute(sql).fetchall()
                except sqlite3.Error as exc:
                    raise ValueError(
                        f"Gold SQL failed in {split_name}[{index}] "
                        f"({record['question']}): {exc}\nSQL: {sql}"
                    ) from exc
                if not rows:
                    raise ValueError(
                        f"Gold SQL returned zero rows in {split_name}[{index}] "
                        f"({record['question']}).\nSQL: {sql}"
                    )
                if all(all(value is None for value in row) for row in rows):
                    raise ValueError(
                        f"Gold SQL returned only NULL values in {split_name}[{index}] "
                        f"({record['question']}).\nSQL: {sql}"
                    )
                checked += 1
    finally:
        conn.close()
    return {"gold_queries_checked": checked, "all_execute": True, "no_empty_results": True}


def main() -> None:
    print("Building synthetic Kenyan SME benchmark v2...")
    create_db()

    train, held_para, held_ent, held_novel = build_splits()
    records_by_split = {
        "train": train,
        "held_out": held_para,
        "held_out_entity": held_ent,
        "held_out_novel": held_novel,
    }

    # Fail fast before writing split files if any gold SQL is invalid or empty.
    validation = validate_gold_examples(records_by_split)

    train_q = {normalize(x["question"]) for x in train}
    question_overlaps = {
        "held_out": len(train_q & {normalize(x["question"]) for x in held_para}),
        "held_out_entity": len(train_q & {normalize(x["question"]) for x in held_ent}),
        "held_out_novel": len(train_q & {normalize(x["question"]) for x in held_novel}),
    }
    if any(question_overlaps.values()):
        raise ValueError(f"Exact question leakage detected: {question_overlaps}")

    train_sql = {normalize(x["sql"]) for x in train}
    sql_overlaps = {
        name: len(train_sql & {normalize(x["sql"]) for x in records})
        for name, records in records_by_split.items() if name != "train"
    }

    manifest = {
        "benchmark_version": "v2",
        "seed": SEED,
        "n_train": len(train),
        "n_held_out": len(held_para),
        "n_held_out_entity": len(held_ent),
        "n_held_out_novel": len(held_novel),
        "overlap_questions_with_train": question_overlaps,
        "exact_normalized_sql_overlap_with_train": sql_overlaps,
        "validation": validation,
        "note": (
            "held_out = paraphrase robustness; held_out_entity = unseen entities "
            "with familiar query templates; held_out_novel = compositional SQL "
            "patterns including HAVING, correlated subqueries, CASE, scalar "
            "aggregates and date grouping. Exact SQL overlap is reported, but "
            "is not a substitute for AST-level structural leakage analysis."
        ),
    }

    write_json(RAW / "train.json", train)
    write_json(RAW / "held_out.json", held_para)
    write_json(RAW / "held_out_entity.json", held_ent)
    write_json(RAW / "held_out_novel.json", held_novel)
    write_json(RAW / "dataset_manifest.json", manifest)

    print(f"Wrote {len(train)} train examples")
    print(f"  held_out.json         : {len(held_para)} (paraphrase)")
    print(f"  held_out_entity.json  : {len(held_ent)} (unseen entities)")
    print(f"  held_out_novel.json   : {len(held_novel)} (compositional SQL)")
    print(f"Validated {validation['gold_queries_checked']} gold queries; no empty results.")
    print("No exact question overlap with the training set.")
    print("Manifest written to data/raw/dataset_manifest.json")
    print("Benchmark v2 data generation complete.")


if __name__ == "__main__":
    main()
'''

SUMMARY_SCRIPT = r'''#!/usr/bin/env python3
"""Summarize per-run results and aggregate repeated seeds (mean +/- sample SD)."""
from __future__ import annotations

import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

RESULTS = Path("experiments/results")
OUT_MD = RESULTS / "summary.md"

SPLIT_ORDER = ["held_out", "held_out_entity", "held_out_novel"]
SPLIT_LABEL = {
    "held_out": "paraphrase",
    "held_out_entity": "entity",
    "held_out_novel": "compositional",
}
RUN_RE = re.compile(
    r"^r(?P<rank>\d+)_lr(?P<lr>.+?)_n(?P<size>\d+)"
    r"(?:_b(?P<benchmark>[A-Za-z0-9.-]+))?_s(?P<seed>\d+)$"
)


def percentage(count, n):
    return round(100.0 * count / n, 4) if n else 0.0


def load_results():
    rows = []
    for path in sorted(RESULTS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        name = path.stem
        match = RUN_RE.match(name)
        run = match.groupdict() if match else {}
        splits = data.get("splits")

        if splits:
            for split_name in SPLIT_ORDER:
                result = splits.get(split_name)
                if not result:
                    continue
                n = result.get("n", 0)
                lo, hi = result.get("execution_accuracy_ci95", (None, None))
                rows.append({
                    "name": name,
                    "split": SPLIT_LABEL.get(split_name, split_name),
                    "n": n,
                    "exact": percentage(result.get("exact_match", 0), n),
                    "exec": percentage(result.get("execution_accuracy", 0), n),
                    "ci": f"{lo}-{hi}" if lo is not None else "",
                    "parse_fail": percentage(result.get("parse_failures", 0), n),
                    "seed": run.get("seed"),
                    "group": (
                        f"r{run['rank']}_lr{run['lr']}_n{run['size']}"
                        f"_b{run.get('benchmark') or 'legacy'}"
                        if match else None
                    ),
                })
        else:
            n = data.get("n", 0)
            rows.append({
                "name": name,
                "split": "legacy",
                "n": n,
                "exact": data.get("exact_match_pct", 0),
                "exec": data.get("execution_accuracy_pct", 0),
                "ci": "",
                "parse_fail": data.get("parse_failures_pct", 0),
                "seed": None,
                "group": None,
            })
    return rows


def aggregate_runs(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["group"] and row["seed"] is not None:
            groups[(row["group"], row["split"])].append(row)

    aggregates = []
    for (name, split), items in sorted(groups.items()):
        if len(items) < 2:
            continue
        values = {}
        for metric in ("exec", "exact", "parse_fail"):
            samples = [item[metric] for item in items]
            values[metric] = (
                f"{statistics.mean(samples):.1f} +/- {statistics.stdev(samples):.1f}"
            )
        aggregates.append({
            "name": name,
            "split": split,
            "seeds": ", ".join(sorted(item["seed"] for item in items)),
            **values,
        })
    return aggregates


def main():
    rows = load_results()
    aggregates = aggregate_runs(rows)

    lines = [
        "# Experiment Summary - LoRA Text-to-SQL (Kenyan SME)",
        "",
        "Hardware target: Lenovo ThinkPad X390 Yoga (CPU only).",
        "Base model: Qwen2.5-0.5B-Instruct.",
        "",
        "Benchmark note: rows with `_bbench2_` use benchmark v2; older rows are retained for historical comparison.",
        "",
        "| Run | Split | N | Exact % | Exec % | 95% CI | Parse-fail % |",
        "|-----|-------|---|---------|--------|--------|--------------|",
    ]

    for row in rows:
        lines.append(
            f"| `{row['name']}` | {row['split']} | {row['n']} | "
            f"{row['exact']:.1f} | {row['exec']:.1f} | {row['ci']} | "
            f"{row['parse_fail']:.1f} |"
        )

    lines.extend(["", "## Multi-seed aggregates (mean +/- sample SD)", ""])
    if aggregates:
        lines.extend([
            "| Configuration | Split | Seeds | Execution % | Exact % | Parse-fail % |",
            "|---------------|-------|-------|-------------|---------|--------------|",
        ])
        for row in aggregates:
            lines.append(
                f"| `{row['name']}` | {row['split']} | {row['seeds']} | "
                f"{row['exec']} | {row['exact']} | {row['parse_fail']} |"
            )
    else:
        lines.append("No configuration has results from at least two seeds yet.")

    lines.extend([
        "",
        "## Interpretation notes",
        "",
        "- Report zero-shot and few-shot baselines before fine-tuned results.",
        "- The entity split tests unseen values with familiar query templates; it is not a structural SQL holdout.",
        "- The compositional split tests combinations such as HAVING, correlated subqueries, CASE, scalar aggregates and date grouping.",
        "- The paraphrase split measures wording robustness; inspect gold-question ambiguity before attributing failures to the model.",
        "- Compare multi-seed means and standard deviations before claiming a configuration is better.",
        "- Preserve failed and regressed runs as part of the experiment record.",
        "",
    ])

    RESULTS.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_MD}")
    print(f"Individual rows: {len(rows)}; multi-seed aggregates: {len(aggregates)}")


if __name__ == "__main__":
    main()
'''


def patch_prepare(content: str) -> str:
    # Make customer-record intent explicit instead of overlapping with list intent.
    content = replace_once(
        content,
        '            "Show me every customer from {e} county.",\n'
        '            "Return all customer records for {e}.",\n',
        '            "Show every customer record, including ID, name, phone and county, for {e}.",\n'
        '            "Return the complete customer records for {e}, with all stored fields.",\n',
        "customer_records training phrasing",
    )
    content = replace_once(
        content,
        '        ["Which customers come from {e}?"],\n',
        '        ["Return complete customer records (ID, name, phone and county) for {e}."],\n',
        "customer_records held-out phrasing",
    )
    content = replace_once(
        content,
        '        ["Tuna bidhaa ngapi za {e} zimebaki?"],\n',
        '        ["Ni idadi gani ya vipande vya {e} vilivyobaki stoo?"],\n',
        "Swahili stock held-out phrasing",
    )

    # Replace the original ten-row novel set with a broader compositional holdout.
    content = replace_region(
        content,
        "# Novel query shapes that never appear in training\nNOVEL_QUERIES = [",
        "\n\n\ndef normalize(text: str) -> str:",
        NOVEL_BLOCK,
        "expanded novel query block",
    )

    # Construct balanced/non-empty synthetic data for the v2 benchmark.
    content = replace_once(
        content,
        '        county = random.choice(COUNTIES)\n',
        '        # Four customers per county makes county-level holdouts testable.\n'
        '        county = COUNTIES[(i - 1) % len(COUNTIES)]\n',
        "balanced county assignment",
    )
    content = replace_once(
        content,
        '        stock = random.randint(5, 120)\n',
        '        # Guarantee non-empty low-stock gold queries at thresholds 10/12/15/18/20.\n'
        '        stock = [5, 12, 18][i - 1] if i <= 3 else random.randint(20, 120)\n',
        "non-empty stock distribution",
    )
    content = replace_once(
        content,
        '        cust_id = random.randint(1, N_CUSTOMERS)\n',
        '        # Reserve the final two customers for the never-ordered holdout queries.\n'
        '        cust_id = random.randint(1, N_CUSTOMERS - 2)\n',
        "guaranteed never-ordered customers",
    )
    content = replace_once(
        content,
        '        n_items = random.randint(1, 4)\n'
        '        total = 0.0\n'
        '        items = []\n'
        '        for _ in range(n_items):\n'
        '            pid = random.randint(1, len(PRODUCTS))\n',
        '        n_items = random.randint(2, 4)\n'
        '        total = 0.0\n'
        '        items = []\n'
        '        # Sample distinct sold products; the final two catalogue items stay unsold.\n'
        '        product_ids = random.sample(range(1, len(PRODUCTS) - 1), n_items)\n'
        '        for pid in product_ids:\n',
        "guaranteed multi-product orders and unsold products",
    )

    return replace_region(
        content,
        "def main() -> None:",
        "",
        NEW_MAIN,
        "validated benchmark-v2 main routine",
    )


def patch_requirements(content: str) -> str:
    new = """# CPU-friendly stack for the Qwen + PEFT + TRL SFT training path.
# Install the CPU PyTorch wheel first (see https://pytorch.org).
# These floors match the APIs used by src/train.py; TRL is pinned to the
# version exercised by the current training implementation.

torch>=2.6.0
transformers>=4.56.2
datasets>=4.7.0
peft>=0.13.0
accelerate>=1.12.0
trl==1.19.0
sqlparse>=0.5.0
pandas>=2.0.0
scikit-learn>=1.5.0
tqdm>=4.66.0
numpy>=1.26.0

# Optional (GPU only – skip on a pure CPU ThinkPad):
# bitsandbytes>=0.44.0
"""
    if content == new:
        return content
    return new


def patch_run_matrix(content: str) -> str:
    content = replace_once(
        content,
        'RANKS=(4 8 16)\nLRS=(0.0001 0.0002)\nSIZES=(100 250 366)          # 366 = all training examples\nSEEDS=(${SEEDS:-42})\n',
        'RANKS=(4 8 16)\nLRS=(0.0001 0.0002)\nBENCHMARK_TAG="${BENCHMARK_TAG:-bench2}"\nSEEDS=(${SEEDS:-42})\n',
        "benchmark tag and dynamic run-matrix sizes",
    )
    content = replace_once(
        content,
        'echo ">>> Building data (always regenerated: it is deterministic)..."\npython data/prepare.py\n',
        'echo ">>> Building benchmark ${BENCHMARK_TAG} data..."\n'
        'python data/prepare.py\n'
        'TRAIN_SIZE="$(python -c \'import json; print(len(json.load(open("data/raw/train.json", encoding="utf-8"))))\')"\n'
        'SIZES=(100 250 "$TRAIN_SIZE")\n'
        'echo ">>> Training sizes: ${SIZES[*]} (full train set: ${TRAIN_SIZE})"\n',
        "build benchmark and derive full training size",
    )
    content = replace_once(
        content,
        'if [[ ! -f experiments/results/baseline.json ]]; then\n'
        '  echo ">>> Zero-shot baseline..."\n'
        '  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct \\\n'
        '    --out experiments/results/baseline.json\n'
        'fi\n'
        'if [[ ! -f experiments/results/fewshot5.json ]]; then\n'
        '  echo ">>> 5-shot baseline..."\n'
        '  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --few-shot 5 \\\n'
        '    --out experiments/results/fewshot5.json\n'
        'fi\n',
        'BASELINE="experiments/results/baseline_${BENCHMARK_TAG}.json"\n'
        'FEWSHOT="experiments/results/fewshot5_${BENCHMARK_TAG}.json"\n'
        'if [[ ! -f "$BASELINE" ]]; then\n'
        '  echo ">>> Zero-shot baseline (${BENCHMARK_TAG})..."\n'
        '  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --out "$BASELINE"\n'
        'fi\n'
        'if [[ ! -f "$FEWSHOT" ]]; then\n'
        '  echo ">>> 5-shot baseline (${BENCHMARK_TAG})..."\n'
        '  python -m src.evaluate --model Qwen/Qwen2.5-0.5B-Instruct --few-shot 5 --out "$FEWSHOT"\n'
        'fi\n',
        "benchmark-specific baseline result files",
    )
    content = replace_once(
        content,
        '        name="r${r}_lr${lr}_n${n}_s${seed}"\n',
        '        name="r${r}_lr${lr}_n${n}_b${BENCHMARK_TAG}_s${seed}"\n',
        "benchmark-specific adapter and result names",
    )
    return content


def patch_gitignore(content: str) -> str:
    if "!experiments/results/summary.md" in content:
        return content
    return replace_once(
        content,
        "!experiments/results/.gitkeep\n",
        "!experiments/results/.gitkeep\n!experiments/results/summary.md\n*.bak.benchmark-v2\n",
        "allow curated summary markdown and ignore source backups",
    )


def patch_readme(content: str) -> str:
    content = content.replace(
        "`held_out_novel.json` | query shapes never trained on (GROUP BY, NOT IN, arithmetic) | no |",
        "`held_out_novel.json` | 30 compositional cases (HAVING, correlated subqueries, CASE, scalar aggregates and date grouping) | no exact SQL overlap intended |",
    )
    content = content.replace(
        "The default grid is 18 trainings per seed. Time one run first and trim the\ngrid in the script if needed.",
        "The default grid is 18 trainings per seed. The full-data size is read from\n`train.json` at runtime, and benchmark-v2 outputs use separate `_bench2_` names\nso older results are not overwritten. Time one run first and trim the grid if needed.",
    )
    content = content.replace(
        "held_out_novel.json   # query shapes never seen in training",
        "held_out_novel.json   # compositional SQL holdout (30 cases)",
    )
    content = content.replace(
        "Training time           | Tiny data (100–366 examples), 3 epochs",
        "Training time           | Tiny data (100–full generated set), 3 epochs",
    )
    content = content.replace(
        "5. Effect of **data size** (100 → 250 → 366).",
        "5. Effect of **data size** (100 → 250 → full generated training set).",
    )
    if content == read_text("README.md"):
        raise SystemExit("PATCH ABORTED: README.md expected benchmark-v2 text was not found")
    return content


def main() -> int:
    if not (ROOT / "data" / "prepare.py").is_file() or not (ROOT / ".git").exists():
        raise SystemExit("Run this script from the root of a git checkout of lora-sql-kenya-sme.")

    staged: dict[str, str] = {}
    staged["data/prepare.py"] = patch_prepare(read_text("data/prepare.py"))
    staged["scripts/summarize_results.py"] = SUMMARY_SCRIPT
    staged["requirements.txt"] = patch_requirements(read_text("requirements.txt"))
    staged["experiments/run_matrix.sh"] = patch_run_matrix(read_text("experiments/run_matrix.sh"))
    staged[".gitignore"] = patch_gitignore(read_text(".gitignore"))
    staged["README.md"] = patch_readme(read_text("README.md"))

    # Validate the shell runner syntax before touching any repository files.
    matrix_text = staged["experiments/run_matrix.sh"]
    if 'BENCHMARK_TAG="${BENCHMARK_TAG:-bench2}"' not in matrix_text:
        raise SystemExit("PATCH ABORTED: benchmark tag setup did not apply")
    if 'SIZES=(100 250 "$TRAIN_SIZE")' not in matrix_text:
        raise SystemExit("PATCH ABORTED: dynamic full-data size did not apply")

    # Back up all changed files first, then write. No original data/results are touched.
    for relative, new_content in staged.items():
        path = ROOT / relative
        backup = path.with_name(path.name + ".bak.benchmark-v2")
        if not backup.exists():
            shutil.copy2(path, backup)
        path.write_text(new_content, encoding="utf-8")
        print(f"[UPDATED] {relative}")

    print("\nBenchmark-v2 source patch applied.")
    print("Backups: *.bak.benchmark-v2")
    print("No generated data, results JSONs, adapters, or models were changed.")
    print("Next: run the validation commands in the accompanying instructions before generating benchmark-v2 data.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
