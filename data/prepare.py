#!/usr/bin/env python3
"""
Build the synthetic Kenyan-SME text-to-SQL benchmark (single script).

Produces in data/raw/:
  sme.db                  SQLite database
  train.json              training examples
  held_out.json           unseen PHRASINGS, entities seen in training (easy)
  held_out_entity.json    unseen phrasings AND unseen entities (counties,
                          products, customer/order ids, thresholds)
  held_out_novel.json     query shapes that never appear in training
  dataset_manifest.json   sizes and leakage checks

Why three held-out sets: with a templated generator, a model can score very
high just by memorising templates. The entity and novel sets measure whether
the adapter generalises beyond that.
"""

import json
import random
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = RAW / "sme.db"
SEED = 42
PARAPHRASE_SAMPLES = 6  # max entities per held-out template in held_out.json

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
    ("Ugali flour 2kg", 180.0), ("Cooking oil 1L", 320.0),
    ("Sugar 1kg", 160.0), ("Milk 500ml", 55.0), ("Bread loaf", 65.0),
    ("Rice 1kg", 220.0), ("Tea leaves 250g", 140.0), ("Soap bar", 45.0),
    ("Maize flour 2kg", 170.0), ("Soda 500ml", 50.0),
    ("Eggs (tray)", 450.0), ("Tomatoes 1kg", 80.0),
]
N_CUSTOMERS, N_ORDERS = 40, 60

# (train entities, unseen entities) per entity kind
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
    "stock": ([30, 50, 70, 90], [40, 60]),
}

ORDER_DETAILS_SQL = (
    "SELECT p.name, oi.quantity, oi.unit_price FROM order_items oi "
    "JOIN products p ON oi.product_id = p.id WHERE oi.order_id = {e};"
)

# family -> (entity kind, SQL template, train phrasings, held-out phrasings)
FAMILIES = {
    "customer_count": ("county",
        "SELECT COUNT(*) FROM customers WHERE county = '{e}';",
        ["How many customers are from {e}?", "Count the customers in {e}.",
         "Give me the number of customers in {e}."],
        ["What is the customer count for {e}?"]),
    "customer_list": ("county",
        "SELECT name, phone FROM customers WHERE county = '{e}';",
        ["List all customers in {e}.",
         "Show customer names and phone numbers for {e}.",
         "Get the customers based in {e}."],
        ["Retrieve the customer list for {e}."]),
    "customer_records": ("county",
        "SELECT * FROM customers WHERE county = '{e}';",
        ["Show me every customer from {e} county.",
         "Return all customer records for {e}."],
        ["Which customers come from {e}?"]),
    "swahili_customer_count": ("county",
        "SELECT COUNT(*) FROM customers WHERE county = '{e}';",
        ["Wateja wangapi wako {e}?", "Idadi ya wateja wa {e} ni ngapi?"],
        ["Ni wateja wangapi kutoka {e}?"]),
    "swahili_customer_list": ("county",
        "SELECT name, phone FROM customers WHERE county = '{e}';",
        ["Orodhesha wateja wa {e}.", "Nionyeshe wateja wa {e}."],
        ["Nipe orodha ya wateja kutoka {e}."]),
    "county_sales": ("county",
        "SELECT SUM(o.total_amount) FROM orders o "
        "JOIN customers c ON o.customer_id = c.id WHERE c.county = '{e}';",
        ["Total amount spent by customers from {e}.",
         "Calculate total sales to customers in {e}."],
        ["How much have customers in {e} spent?"]),
    "product_price": ("product",
        "SELECT unit_price FROM products WHERE name = '{e}';",
        ["What is the price of {e}?", "How much does {e} cost?",
         "Bei ya {e} ni ngapi?"],
        ["Nipe bei ya {e}."]),
    "product_stock": ("product",
        "SELECT stock_quantity FROM products WHERE name = '{e}';",
        ["How much stock do we have for {e}?",
         "Show remaining stock for {e}.", "Stock ya {e} imebaki ngapi?"],
        ["Tuna bidhaa ngapi za {e} zimebaki?"]),
    "customer_order_count": ("customer",
        "SELECT COUNT(*) FROM orders WHERE customer_id = {e};",
        ["How many orders has customer {e} placed?",
         "Count orders for customer number {e}."],
        ["Give me the number of orders placed by customer {e}."]),
    "order_details": ("order", ORDER_DETAILS_SQL,
        ["Show order details for order number {e}.",
         "List the products and quantities in order {e}."],
        ["Which items were included in order number {e}?"]),
    "price_filter": ("price",
        "SELECT name, unit_price FROM products WHERE unit_price < {e};",
        ["List products that cost less than {e} shillings."],
        ["Which products are priced below KSh {e}?"]),
    "low_stock": ("stock",
        "SELECT name, stock_quantity FROM products WHERE stock_quantity < {e};",
        ["Which products have fewer than {e} units in stock?"],
        ["Find products with remaining stock below {e}."]),
}

# (train question, held-out paraphrase, SQL) -- no entities
FIXED = [
    ("What is the total sales amount so far?",
     "Calculate total revenue from all orders.",
     "SELECT SUM(total_amount) FROM orders;"),
    ("What is the average order value?",
     "Find the mean value of an order.",
     "SELECT AVG(total_amount) FROM orders;"),
    ("Show the top 5 most expensive products.",
     "Return the five highest-priced products.",
     "SELECT name, unit_price FROM products ORDER BY unit_price DESC LIMIT 5;"),
    ("List orders placed after 2025-06-01.",
     "Get all orders dated later than June 1, 2025.",
     "SELECT * FROM orders WHERE order_date > '2025-06-01';"),
    ("Show customers who have placed at least one order.",
     "Return customers with at least one order.",
     "SELECT DISTINCT c.name FROM customers c JOIN orders o ON c.id = o.customer_id;"),
    ("How many items were sold in total?",
     "Calculate the total quantity sold.",
     "SELECT SUM(quantity) FROM order_items;"),
    ("Which product has the highest stock?",
     "Identify the product with the largest stock quantity.",
     "SELECT name, stock_quantity FROM products ORDER BY stock_quantity DESC LIMIT 1;"),
    ("List all products and their prices.",
     "Give me every product and its unit price.",
     "SELECT name, unit_price FROM products;"),
    ("Find the customer with the most orders.",
     "Which customer placed the greatest number of orders?",
     "SELECT customer_id, COUNT(*) AS order_count FROM orders "
     "GROUP BY customer_id ORDER BY order_count DESC LIMIT 1;"),
    ("How many orders are in the database?",
     "Count all orders recorded in the database.",
     "SELECT COUNT(*) FROM orders;"),
]

# Extra training-only fixed questions
FIXED_TRAIN_ONLY = [
    ("What is the cheapest product price?", "SELECT MIN(unit_price) FROM products;"),
    ("What is the most expensive product price?", "SELECT MAX(unit_price) FROM products;"),
    ("How many customers do we have?", "SELECT COUNT(*) FROM customers;"),
    ("What is the total stock across all products?", "SELECT SUM(stock_quantity) FROM products;"),
    ("Show the five most recent orders.", "SELECT * FROM orders ORDER BY order_date DESC LIMIT 5;"),
    ("Which counties have customers?", "SELECT DISTINCT county FROM customers ORDER BY county;"),
]

# Query SHAPES never seen in training (GROUP BY per group, NOT IN, arithmetic...)
NOVEL = [
    ("How many products do we sell?", "SELECT COUNT(*) FROM products;"),
    ("What is the average product price?", "SELECT AVG(unit_price) FROM products;"),
    ("Which county has the most customers?",
     "SELECT county, COUNT(*) AS n FROM customers GROUP BY county ORDER BY n DESC LIMIT 1;"),
    ("How many customers are there in each county?",
     "SELECT county, COUNT(*) FROM customers GROUP BY county;"),
    ("Show total quantity sold for each product.",
     "SELECT p.name, SUM(oi.quantity) FROM order_items oi "
     "JOIN products p ON oi.product_id = p.id GROUP BY p.name;"),
    ("List customers who have never placed an order.",
     "SELECT name FROM customers WHERE id NOT IN (SELECT customer_id FROM orders);"),
    ("What is the total value of stock on hand?",
     "SELECT SUM(unit_price * stock_quantity) FROM products;"),
    ("Show orders with a total above 1000 shillings.",
     "SELECT * FROM orders WHERE total_amount > 1000;"),
    ("How many orders were placed in March 2025?",
     "SELECT COUNT(*) FROM orders WHERE order_date LIKE '2025-03-%';"),
    ("List customers in Nairobi in alphabetical order.",
     "SELECT name FROM customers WHERE county = 'Nairobi' ORDER BY name;"),
]


def create_db():
    rng = random.Random(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    conn = sqlite3.connect(DB)
    conn.executescript((ROOT / "data" / "schema.sql").read_text())
    for i in range(1, N_CUSTOMERS + 1):
        conn.execute(
            "INSERT INTO customers VALUES (?, ?, ?, ?)",
            (i, f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
             f"07{rng.randint(10, 99)}{rng.randint(100000, 999999)}",
             rng.choice(COUNTIES)),
        )
    for i, (name, price) in enumerate(PRODUCTS, 1):
        conn.execute("INSERT INTO products VALUES (?, ?, ?, ?)",
                     (i, name, price, rng.randint(5, 120)))
    item_id = 1
    for order_id in range(1, N_ORDERS + 1):
        date = f"2025-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}"
        items, total = [], 0.0
        for _ in range(rng.randint(1, 4)):
            pid, qty = rng.randint(1, len(PRODUCTS)), rng.randint(1, 5)
            price = PRODUCTS[pid - 1][1]
            total += qty * price
            items.append((item_id, order_id, pid, qty, price))
            item_id += 1
        conn.execute("INSERT INTO orders VALUES (?, ?, ?, ?)",
                     (order_id, rng.randint(1, N_CUSTOMERS), date, round(total, 2)))
        conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", items)
    conn.commit()
    conn.close()
    print(f"Created {DB}")


def norm(text):
    return re.sub(r"\s+", " ", text).strip().casefold()


def rec(question, sql, family):
    return {"question": question, "sql": sql, "family": family}


def build_splits():
    rng = random.Random(SEED)
    train, held, held_entity, novel = [], [], [], []

    for family, (kind, sql_t, train_q, held_q) in FAMILIES.items():
        seen, unseen = ENTITIES[kind]
        for e in seen:
            for q in train_q:
                train.append(rec(q.format(e=e), sql_t.format(e=e), family))
        for q in held_q:
            for e in rng.sample(seen, min(PARAPHRASE_SAMPLES, len(seen))):
                held.append(rec(q.format(e=e), sql_t.format(e=e), family))
            for e in unseen:
                held_entity.append(rec(q.format(e=e), sql_t.format(e=e), family))

    for q_train, q_held, sql in FIXED:
        train.append(rec(q_train, sql, "business_analytics"))
        held.append(rec(q_held, sql, "business_analytics"))
    for q, sql in FIXED_TRAIN_ONLY:
        train.append(rec(q, sql, "business_analytics"))
    for q, sql in NOVEL:
        novel.append(rec(q, sql, "novel"))

    for split in (train, held, held_entity, novel):
        rng.shuffle(split)
    return train, held, held_entity, novel


def validate(splits):
    train, held, held_entity, novel = splits
    train_q = {norm(x["question"]) for x in train}
    train_sql = {norm(x["sql"]) for x in train}
    for name, split in (("held_out", held), ("held_out_entity", held_entity),
                        ("held_out_novel", novel)):
        qs = [norm(x["question"]) for x in split]
        if len(set(qs)) != len(qs):
            raise ValueError(f"{name}: duplicate questions")
        if set(qs) & train_q:
            raise ValueError(f"{name}: question overlaps training")
    if len(train_q) != len(train):
        raise ValueError("duplicate training questions")
    # Entity/novel sets must not share any gold SQL with training.
    for name, split in (("held_out_entity", held_entity), ("held_out_novel", novel)):
        if any(norm(x["sql"]) in train_sql for x in split):
            raise ValueError(f"{name}: gold SQL also appears in training")

    conn = sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)
    for name, split in (("train", train), ("held_out", held),
                        ("held_out_entity", held_entity), ("held_out_novel", novel)):
        for ex in split:
            if not ex["sql"].upper().startswith("SELECT"):
                raise ValueError(f"{name}: non-SELECT {ex['sql']}")
            try:
                rows = conn.execute(ex["sql"]).fetchall()
            except sqlite3.Error as exc:
                raise ValueError(f"{name}: invalid gold SQL {ex['sql']}: {exc}") from exc
            # An empty gold result lets any empty-returning wrong query pass.
            if name != "train" and not rows:
                raise ValueError(f"{name}: gold returns no rows: {ex['question']}")
    conn.close()


def main():
    create_db()
    splits = build_splits()
    validate(splits)
    train, held, held_entity, novel = splits
    files = {
        "train.json": train, "held_out.json": held,
        "held_out_entity.json": held_entity, "held_out_novel.json": novel,
    }
    for fname, data in files.items():
        (RAW / fname).write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "seed": SEED,
        "sizes": {k: len(v) for k, v in files.items()},
        "checks": {
            "question_overlap_with_train": 0,
            "entity_and_novel_gold_sql_overlap_with_train": 0,
            "empty_gold_results_in_held_out": 0,
        },
        "unseen_entities": {k: v[1] for k, v in ENTITIES.items()},
        "note": "held_out.json = new phrasings only (seen entities, SQL may repeat). "
                "held_out_entity.json = new phrasings + unseen entities. "
                "held_out_novel.json = unseen query shapes.",
    }
    (RAW / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2))
    print("Dataset sizes:", manifest["sizes"])
    print("All leakage and SQL validation checks passed.")


if __name__ == "__main__":
    main()
