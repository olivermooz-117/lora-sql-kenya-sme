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
            "Show me every customer from {e} county.",
            "Return all customer records for {e}.",
        ],
        ["Which customers come from {e}?"],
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
        ["Tuna bidhaa ngapi za {e} zimebaki?"],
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

# Novel query shapes that never appear in training
NOVEL_QUERIES = [
    ("How many products cost more than 200 shillings?",
     "SELECT COUNT(*) FROM products WHERE unit_price > 200;"),
    ("List the counties that have more than 3 customers.",
     "SELECT county, COUNT(*) AS cnt FROM customers GROUP BY county HAVING COUNT(*) > 3;"),
    ("What is the total quantity of Ugali flour 2kg that has been ordered?",
     "SELECT SUM(oi.quantity) FROM order_items oi "
     "JOIN products p ON oi.product_id = p.id WHERE p.name = 'Ugali flour 2kg';"),
    ("Show customers who have never placed an order.",
     "SELECT name FROM customers WHERE id NOT IN (SELECT customer_id FROM orders);"),
    ("What is the average unit price of products that are low on stock (under 30)?",
     "SELECT AVG(unit_price) FROM products WHERE stock_quantity < 30;"),
    ("List the top 3 customers by total amount spent.",
     "SELECT c.name, SUM(o.total_amount) AS spent FROM customers c "
     "JOIN orders o ON c.id = o.customer_id GROUP BY c.id ORDER BY spent DESC LIMIT 3;"),
    ("How many distinct products appear in order items?",
     "SELECT COUNT(DISTINCT product_id) FROM order_items;"),
    ("Find products that have never been ordered.",
     "SELECT name FROM products WHERE id NOT IN (SELECT product_id FROM order_items);"),
    ("What is the total revenue from orders placed in the first half of 2025?",
     "SELECT SUM(total_amount) FROM orders WHERE order_date < '2025-07-01';"),
    ("Show the product name and total quantity sold for every product.",
     "SELECT p.name, SUM(oi.quantity) AS total_qty FROM products p "
     "JOIN order_items oi ON p.id = oi.product_id GROUP BY p.id ORDER BY total_qty DESC;"),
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
        county = random.choice(COUNTIES)
        cur.execute(
            "INSERT INTO customers (id, name, phone, county) VALUES (?, ?, ?, ?)",
            (i, name, phone, county),
        )

    for i, (pname, price) in enumerate(PRODUCTS, 1):
        stock = random.randint(5, 120)
        cur.execute(
            "INSERT INTO products (id, name, unit_price, stock_quantity) VALUES (?, ?, ?, ?)",
            (i, pname, price, stock),
        )

    order_id = 1
    item_id = 1
    for _ in range(N_ORDERS):
        cust_id = random.randint(1, N_CUSTOMERS)
        day = random.randint(1, 28)
        month = random.randint(1, 11)
        date = f"2025-{month:02d}-{day:02d}"
        n_items = random.randint(1, 4)
        total = 0.0
        items = []
        for _ in range(n_items):
            pid = random.randint(1, len(PRODUCTS))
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


def add(records: list, question: str, sql: str, family: str) -> None:
    records.append({
        "question": question,
        "sql": sql,
        "family": family,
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
                add(train, q.format(e=e), sql, family)

        # Paraphrase held-out (seen entities + new phrasing)
        for e in train_ents[:6]:          # limit size
            sql = sql_tmpl.format(e=e)
            for q in held_phrasings:
                add(held_paraphrase, q.format(e=e), sql, family)

        # Entity held-out (unseen entities + new phrasing)
        for e in unseen_ents:
            sql = sql_tmpl.format(e=e)
            for q in held_phrasings:
                add(held_entity, q.format(e=e), sql, family)
            # also add one train-style phrasing for variety
            if train_phrasings:
                add(held_entity, train_phrasings[0].format(e=e), sql, family)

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


def main() -> None:
    print("Building synthetic Kenyan SME dataset (three held-out sets)...")
    create_db()

    train, held_para, held_ent, held_novel = build_splits()

    write_json(RAW / "train.json", train)
    write_json(RAW / "held_out.json", held_para)
    write_json(RAW / "held_out_entity.json", held_ent)
    write_json(RAW / "held_out_novel.json", held_novel)

    # Manifest + basic leakage checks
    train_q = {normalize(x["question"]) for x in train}
    para_q = {normalize(x["question"]) for x in held_para}
    ent_q = {normalize(x["question"]) for x in held_ent}
    novel_q = {normalize(x["question"]) for x in held_novel}

    overlap_para = train_q & para_q
    overlap_ent = train_q & ent_q
    overlap_novel = train_q & novel_q

    manifest = {
        "seed": SEED,
        "n_train": len(train),
        "n_held_out": len(held_para),
        "n_held_out_entity": len(held_ent),
        "n_held_out_novel": len(held_novel),
        "overlap_questions_with_train": {
            "held_out": len(overlap_para),
            "held_out_entity": len(overlap_ent),
            "held_out_novel": len(overlap_novel),
        },
        "note": "held_out = paraphrase (entities seen). "
                "held_out_entity = unseen entities. "
                "held_out_novel = new query shapes.",
    }
    write_json(RAW / "dataset_manifest.json", manifest)

    print(f"Wrote {len(train)} train examples")
    print(f"  held_out.json         : {len(held_para)} (paraphrase)")
    print(f"  held_out_entity.json  : {len(held_ent)} (unseen entities)")
    print(f"  held_out_novel.json   : {len(held_novel)} (novel shapes)")
    print(f"Manifest written to data/raw/dataset_manifest.json")
    if overlap_para or overlap_ent or overlap_novel:
        print("WARNING: some question overlap detected – check manifest")
    else:
        print("No exact question overlap with train set.")
    print("Done.")


if __name__ == "__main__":
    main()
