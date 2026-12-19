#!/usr/bin/env python3
"""
Build the synthetic Kenyan-SME text-to-SQL benchmark.

Produces in data/raw/:
  sme.db                  SQLite database
  train.json              training examples
  held_out.json           new phrasings, entities seen in training (easy)
  held_out_entity.json    new phrasings + unseen entities (harder)
  held_out_novel.json     query shapes never seen in training
  dataset_manifest.json   sizes + basic leakage checks
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
DB = RAW / "sme.db"

SEED = 42
random.seed(SEED)

# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------

COUNTIES = [
    "Nairobi", "Mombasa", "Kisumu", "Nakuru", "Kiambu",
    "Uasin Gishu", "Kilifi", "Machakos", "Kajiado", "Nyeri",
]

FIRST_NAMES = [
    "Wanjiku", "Otieno", "Achieng", "Kamau", "Njeri", "Omondi",
    "Wambui", "Kipchoge", "Amina", "Juma", "Mwangi", "Atieno",
    "Baraka", "Faith", "Brian", "Grace", "Peter", "Mercy",
]

LAST_NAMES = [
    "Ochieng", "Kamau", "Wanjiru", "Otieno", "Kiprop", "Njenga",
    "Mwangi", "Auma", "Odhiambo", "Chebet", "Mutua", "Wekesa",
]

PRODUCTS = [
    ("Ugali flour 2kg", 180.0),
    ("Cooking oil 1L", 320.0),
    ("Sugar 1kg", 160.0),
    ("Milk 500ml", 55.0),
    ("Bread loaf", 65.0),
    ("Rice 1kg", 220.0),
    ("Tea leaves 250g", 140.0),
    ("Soap bar", 45.0),
    ("Maize flour 2kg", 170.0),
    ("Soda 500ml", 50.0),
    ("Eggs (tray)", 450.0),
    ("Tomatoes 1kg", 80.0),
]

N_CUSTOMERS = 40
N_ORDERS = 60

# Train entities vs held-out (unseen) entities
ENTITIES = {
    "county": (
        [c for c in COUNTIES if c not in ("Kajiado", "Machakos")],
        ["Kajiado", "Machakos"],
    ),
    "product": (
        [p for p, _ in PRODUCTS if p not in ("Tea leaves 250g", "Eggs (tray)")],
        ["Tea leaves 250g", "Eggs (tray)"],
    ),
    "customer": (list(range(1, 33)), list(range(33, 41))),
    "order": (list(range(1, 49)), list(range(49, 61))),
    "price": (
        [80, 100, 120, 150, 180, 200, 220, 250, 300, 350, 400, 450, 500, 600],
        [90, 130, 160, 210, 275, 425],
    ),
    "stock": ([10, 15, 20, 25, 30, 50], [12, 18, 40, 60]),
}

ORDER_DETAILS_SQL = (
    "SELECT p.name, oi.quantity, oi.unit_price "
    "FROM order_items oi "
    "JOIN products p ON oi.product_id = p.id "
    "WHERE oi.order_id = {e};"
)

# family -> (entity_kind, sql_template, train_phrasings, held_phrasings)
FAMILIES = {
    "customer_count": (
        "county",
        "SELECT COUNT(*) FROM customers WHERE county = '{e}';",
        [
            "How many customers are from {e}?",
            "Count the customers in {e}.",
            "Give me the number of customers in {e}.",
        ],
        ["What is the customer count for {e}?"],
    ),
    "customer_list": (
        "county",
        "SELECT name, phone FROM customers WHERE county = '{e}';",
        [
            "List all customers in {e}.",
            "Show customer names and phone numbers for {e}.",
            "Get the customers based in {e}.",
        ],
        ["Retrieve the customer list for {e}."],
    ),
    "customer_records": (
        "county",
        "SELECT * FROM customers WHERE county = '{e}';",
        [
            "Show every customer record, including ID, name, phone and county, for {e}.",
            "Return the complete customer records for {e}, with all stored fields.",
        ],
        ["Return complete customer records (ID, name, phone and county) for {e}."],
    ),
    "swahili_customer_count": (
        "county",
        "SELECT COUNT(*) FROM customers WHERE county = '{e}';",
        [
            "Wateja wangapi wako {e}?",
            "Idadi ya wateja wa {e} ni ngapi?",
        ],
        ["Ni wateja wangapi kutoka {e}?"],
    ),
    "swahili_customer_list": (
        "county",
        "SELECT name, phone FROM customers WHERE county = '{e}';",
        [
            "Orodhesha wateja wa {e}.",
            "Nionyeshe wateja wa {e}.",
        ],
        ["Nipe orodha ya wateja kutoka {e}."],
    ),
    "county_sales": (
        "county",
        "SELECT SUM(o.total_amount) FROM orders o "
        "JOIN customers c ON o.customer_id = c.id WHERE c.county = '{e}';",
        [
            "Total amount spent by customers from {e}.",
            "Calculate total sales to customers in {e}.",
        ],
        ["How much have customers in {e} spent?"],
    ),
    "product_price": (
        "product",
        "SELECT unit_price FROM products WHERE name = '{e}';",
        [
            "What is the price of {e}?",
            "How much does {e} cost?",
            "Bei ya {e} ni ngapi?",
        ],
        ["Nipe bei ya {e}."],
    ),
    "product_stock": (
        "product",
        "SELECT stock_quantity FROM products WHERE name = '{e}';",
        [
            "How much stock do we have for {e}?",
            "Show remaining stock for {e}.",
            "Stock ya {e} imebaki ngapi?",
        ],
        ["Ni idadi gani ya vipande vya {e} vilivyobaki stoo?"],
    ),
    "customer_order_count": (
        "customer",
        "SELECT COUNT(*) FROM orders WHERE customer_id = {e};",
        [
            "How many orders has customer {e} placed?",
            "Count orders for customer number {e}.",
        ],
        ["Give me the number of orders placed by customer {e}."],
    ),
    "order_details": (
        "order",
        ORDER_DETAILS_SQL,
        [
            "Show order details for order number {e}.",
            "List the products and quantities in order {e}.",
        ],
        ["Which items were included in order number {e}?"],
    ),
    "price_filter": (
        "price",
        "SELECT name, unit_price FROM products WHERE unit_price < {e};",
        ["List products that cost less than {e} shillings."],
        ["Which products are priced below KSh {e}?"],
    ),
    "low_stock": (
        "stock",
        "SELECT name, stock_quantity FROM products WHERE stock_quantity < {e};",
        ["Which products have fewer than {e} units in stock?"],
        ["Find products with remaining stock below {e}."],
    ),
}

# Fixed business queries (no entity parameter)
FIXED_TRAIN = [
    ("What is the total sales amount so far?",
     "SELECT SUM(total_amount) FROM orders;"),
    ("What is the average order value?",
     "SELECT AVG(total_amount) FROM orders;"),
    ("Show the top 5 most expensive products.",
     "SELECT name, unit_price FROM products ORDER BY unit_price DESC LIMIT 5;"),
    ("List orders placed after 2025-06-01.",
     "SELECT * FROM orders WHERE order_date > '2025-06-01';"),
    ("Show customers who have placed at least one order.",
     "SELECT DISTINCT c.name FROM customers c JOIN orders o ON c.id = o.customer_id;"),
    ("How many items were sold in total?",
     "SELECT SUM(quantity) FROM order_items;"),
    ("Which product has the highest stock?",
     "SELECT name, stock_quantity FROM products ORDER BY stock_quantity DESC LIMIT 1;"),
    ("List all products and their prices.",
     "SELECT name, unit_price FROM products;"),
    ("Find the customer with the most orders.",
     "SELECT customer_id, COUNT(*) AS order_count FROM orders "
     "GROUP BY customer_id ORDER BY order_count DESC LIMIT 1;"),
    ("How many orders are in the database?",
     "SELECT COUNT(*) FROM orders;"),
    ("What is the cheapest product price?",
     "SELECT MIN(unit_price) FROM products;"),
    ("What is the most expensive product price?",
     "SELECT MAX(unit_price) FROM products;"),
    ("How many customers do we have?",
     "SELECT COUNT(*) FROM customers;"),
    ("What is the total stock across all products?",
     "SELECT SUM(stock_quantity) FROM products;"),
    ("Show the five most recent orders.",
     "SELECT * FROM orders ORDER BY order_date DESC LIMIT 5;"),
    ("Which counties have customers?",
     "SELECT DISTINCT county FROM customers ORDER BY county;"),
]

FIXED_HELD = [
    ("Calculate total revenue from all orders.",
     "SELECT SUM(total_amount) FROM orders;"),
    ("Find the mean value of an order.",
     "SELECT AVG(total_amount) FROM orders;"),
    ("Return the five highest-priced products.",
     "SELECT name, unit_price FROM products ORDER BY unit_price DESC LIMIT 5;"),
    ("Get all orders dated later than June 1, 2025.",
     "SELECT * FROM orders WHERE order_date > '2025-06-01';"),
    ("Return customers with at least one order.",
     "SELECT DISTINCT c.name FROM customers c JOIN orders o ON c.id = o.customer_id;"),
    ("Calculate the total quantity sold.",
     "SELECT SUM(quantity) FROM order_items;"),
    ("Identify the product with the largest stock quantity.",
     "SELECT name, stock_quantity FROM products ORDER BY stock_quantity DESC LIMIT 1;"),
    ("Give me every product and its unit price.",
     "SELECT name, unit_price FROM products;"),
    ("Which customer placed the greatest number of orders?",
     "SELECT customer_id, COUNT(*) AS order_count FROM orders "
     "GROUP BY customer_id ORDER BY order_count DESC LIMIT 1;"),
    ("Count all orders recorded in the database.",
     "SELECT COUNT(*) FROM orders;"),
]

# Compositional SQL holdout: patterns not represented in the training templates.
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
]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def make_phone() -> str:
    return f"07{random.randint(10, 99)}{random.randint(100000, 999999)}"


def create_db() -> None:
    if DB.exists():
        DB.unlink()
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    schema = (ROOT / "data" / "schema.sql").read_text()
    cur.executescript(schema)

    for i in range(1, N_CUSTOMERS + 1):
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        phone = make_phone()
        # Four customers per county makes county-level holdouts testable.
        county = COUNTIES[(i - 1) % len(COUNTIES)]
        cur.execute(
            "INSERT INTO customers (id, name, phone, county) VALUES (?, ?, ?, ?)",
            (i, name, phone, county),
        )

    for i, (pname, price) in enumerate(PRODUCTS, 1):
        # Guarantee non-empty low-stock gold queries at thresholds 10/12/15/18/20.
        stock = [5, 12, 18][i - 1] if i <= 3 else random.randint(20, 120)
        cur.execute(
            "INSERT INTO products (id, name, unit_price, stock_quantity) VALUES (?, ?, ?, ?)",
            (i, pname, price, stock),
        )

    order_id = 1
    item_id = 1
    for _ in range(N_ORDERS):
        # Reserve the final two customers for the never-ordered holdout queries.
        cust_id = random.randint(1, N_CUSTOMERS - 2)
        day = random.randint(1, 28)
        month = random.randint(1, 11)
        date = f"2025-{month:02d}-{day:02d}"
        n_items = random.randint(2, 4)
        total = 0.0
        items = []
        # Sample distinct sold products; the final two catalogue items stay unsold.
        product_ids = random.sample(range(1, len(PRODUCTS) - 1), n_items)
        for pid in product_ids:
            qty = random.randint(1, 5)
            price = PRODUCTS[pid - 1][1]
            total += qty * price
            items.append((item_id, order_id, pid, qty, price))
            item_id += 1
        cur.execute(
            "INSERT INTO orders (id, customer_id, order_date, total_amount) VALUES (?, ?, ?, ?)",
            (order_id, cust_id, date, round(total, 2)),
        )
        for it in items:
            cur.execute(
                "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price) "
                "VALUES (?, ?, ?, ?, ?)",
                it,
            )
        order_id += 1

    conn.commit()
    conn.close()
    print(f"Created {DB}")


# Row order is only part of the correct answer when the question asks for
# ranking/sorting. Gold queries often carry an ORDER BY for determinism; an
# answer without it is still correct unless the question demanded an order.
ORDER_CUE = re.compile(
    r"\b(top|highest|lowest|most|largest|smallest|cheapest|earliest|latest|"
    r"alphabetical(ly)?|ascending|descending|sorted|ranked|in order)\b",
    re.IGNORECASE,
)


def needs_order(question: str, sql: str) -> bool:
    return bool(ORDER_CUE.search(question)) and "order by" in sql.lower()


def add(records: list, question: str, sql: str, family: str, template: str | None = None) -> None:
    """`template` is the phrasing before the entity is filled in. It lets
    results be grouped by phrasing: examples that differ only by entity fail
    or pass together, so they are not independent samples."""
    records.append({
        "question": question,
        "sql": sql,
        "family": family,
        "template": template or question,
        "ordered": needs_order(question, sql),
    })


def build_splits():
    train: list[dict] = []
    held_paraphrase: list[dict] = []   # held_out.json
    held_entity: list[dict] = []       # held_out_entity.json

    # 1. Family-based examples
    for family, (kind, sql_tmpl, train_phrasings, held_phrasings) in FAMILIES.items():
        train_ents, unseen_ents = ENTITIES[kind]

        # Training examples (seen entities + train phrasings)
        for e in train_ents:
            sql = sql_tmpl.format(e=e)
            for q in train_phrasings:
                add(train, q.format(e=e), sql, family, q)

        # Paraphrase held-out (seen entities + new phrasing)
        for e in train_ents[:6]:          # limit size
            sql = sql_tmpl.format(e=e)
            for q in held_phrasings:
                add(held_paraphrase, q.format(e=e), sql, family, q)

        # Entity held-out (unseen entities + new phrasing)
        for e in unseen_ents:
            sql = sql_tmpl.format(e=e)
            for q in held_phrasings:
                add(held_entity, q.format(e=e), sql, family, q)
            # also add one train-style phrasing for variety
            if train_phrasings:
                add(held_entity, train_phrasings[0].format(e=e), sql, family, train_phrasings[0])

    # 2. Fixed business queries
    for q, sql in FIXED_TRAIN:
        add(train, q, sql, "business_analytics")
    for q, sql in FIXED_HELD:
        add(held_paraphrase, q, sql, "business_analytics")

    # 3. Novel query shapes
    held_novel = []
    for q, sql in NOVEL_QUERIES:
        add(held_novel, q, sql, "novel")

    # Deduplicate by normalized question
    def dedup(records: list[dict]) -> list[dict]:
        seen = set()
        unique = []
        for r in records:
            key = normalize(r["question"])
            if key not in seen:
                seen.add(key)
                unique.append(r)
        return unique

    train = dedup(train)
    held_paraphrase = dedup(held_paraphrase)
    held_entity = dedup(held_entity)
    held_novel = dedup(held_novel)

    # Shuffle train for good measure
    random.shuffle(train)

    return train, held_paraphrase, held_entity, held_novel


def write_json(path: Path, data: list) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def validate_gold_examples(records_by_split: dict[str, list[dict]]) -> dict:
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