#!/usr/bin/env python3
"""
Generate a small synthetic text-to-SQL dataset for a Kenyan SME retail schema.
Produces:
  - data/raw/sme.db
  - data/raw/train.json
  - data/raw/held_out.json
"""

import json
import random
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

SEED = 42
random.seed(SEED)

COUNTIES = [
    "Nairobi", "Mombasa", "Kisumu", "Nakuru", "Kiambu",
    "Uasin Gishu", "Kilifi", "Machakos", "Kajiado", "Nyeri"
]

FIRST_NAMES = [
    "Wanjiku", "Otieno", "Achieng", "Kamau", "Njeri", "Omondi",
    "Wambui", "Kipchoge", "Amina", "Juma", "Mwangi", "Atieno",
    "Baraka", "Faith", "Brian", "Grace", "Peter", "Mercy"
]

LAST_NAMES = [
    "Ochieng", "Kamau", "Wanjiru", "Otieno", "Kiprop", "Njenga",
    "Mwangi", "Auma", "Odhiambo", "Chebet", "Mutua", "Wekesa"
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


def make_phone():
    return f"07{random.randint(10, 99)}{random.randint(100000, 999999)}"


def create_db():
    db_path = RAW / "sme.db"
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    schema = (ROOT / "data" / "schema.sql").read_text()
    cur.executescript(schema)

    for i in range(1, 41):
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
    for _ in range(60):
        cust_id = random.randint(1, 40)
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
                "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price) VALUES (?, ?, ?, ?, ?)",
                it,
            )
        order_id += 1

    conn.commit()
    conn.close()
    print(f"Created {db_path}")


def generate_examples(n_train=400, n_held=80):
    examples = []

    for county in COUNTIES:
        examples.append({
            "question": f"How many customers are from {county}?",
            "sql": f"SELECT COUNT(*) FROM customers WHERE county = '{county}';"
        })
        examples.append({
            "question": f"List all customers in {county}.",
            "sql": f"SELECT name, phone FROM customers WHERE county = '{county}';"
        })
        examples.append({
            "question": f"Show me customers from {county} county.",
            "sql": f"SELECT * FROM customers WHERE county = '{county}';"
        })
        examples.append({
            "question": f"Wateja wangapi wako {county}?",
            "sql": f"SELECT COUNT(*) FROM customers WHERE county = '{county}';"
        })
        examples.append({
            "question": f"Orodhesha wateja wa {county}.",
            "sql": f"SELECT name, phone FROM customers WHERE county = '{county}';"
        })
        examples.append({
            "question": f"Total amount spent by customers from {county}.",
            "sql": f"SELECT SUM(o.total_amount) FROM orders o JOIN customers c ON o.customer_id = c.id WHERE c.county = '{county}';"
        })

    for product, _ in PRODUCTS:
        examples.append({
            "question": f"What is the price of {product}?",
            "sql": f"SELECT unit_price FROM products WHERE name = '{product}';"
        })
        examples.append({
            "question": f"How much stock do we have for {product}?",
            "sql": f"SELECT stock_quantity FROM products WHERE name = '{product}';"
        })
        examples.append({
            "question": f"Bei ya {product} ni ngapi?",
            "sql": f"SELECT unit_price FROM products WHERE name = '{product}';"
        })
        examples.append({
            "question": f"Stock ya {product} imebaki ngapi?",
            "sql": f"SELECT stock_quantity FROM products WHERE name = '{product}';"
        })

    for price in [100, 150, 200, 250, 300]:
        examples.append({
            "question": f"List products that cost less than {price} shillings.",
            "sql": f"SELECT name, unit_price FROM products WHERE unit_price < {price};"
        })

    fixed = [
        ("Which products are low on stock (less than 20)?",
         "SELECT name, stock_quantity FROM products WHERE stock_quantity < 20;"),
        ("What is the total sales amount so far?",
         "SELECT SUM(total_amount) FROM orders;"),
        ("Show the top 5 most expensive products.",
         "SELECT name, unit_price FROM products ORDER BY unit_price DESC LIMIT 5;"),
        ("List orders placed after 2025-06-01.",
         "SELECT * FROM orders WHERE order_date > '2025-06-01';"),
        ("What is the average order value?",
         "SELECT AVG(total_amount) FROM orders;"),
        ("Show customers who have placed at least one order.",
         "SELECT DISTINCT c.name FROM customers c JOIN orders o ON c.id = o.customer_id;"),
        ("How many items were sold in total?",
         "SELECT SUM(quantity) FROM order_items;"),
        ("Which product has the highest stock?",
         "SELECT name, stock_quantity FROM products ORDER BY stock_quantity DESC LIMIT 1;"),
        ("List all products and their prices.",
         "SELECT name, unit_price FROM products;"),
        ("Find the customer with the most orders.",
         "SELECT customer_id, COUNT(*) as cnt FROM orders GROUP BY customer_id ORDER BY cnt DESC LIMIT 1;"),
    ]
    for q, s in fixed:
        examples.append({"question": q, "sql": s})

    for cid in range(1, 21):
        examples.append({
            "question": f"How many orders has customer {cid} placed?",
            "sql": f"SELECT COUNT(*) FROM orders WHERE customer_id = {cid};"
        })
    for oid in range(1, 31):
        examples.append({
            "question": f"Show order details for order number {oid}.",
            "sql": f"SELECT p.name, oi.quantity, oi.unit_price FROM order_items oi JOIN products p ON oi.product_id = p.id WHERE oi.order_id = {oid};"
        })

    random.shuffle(examples)
    seen = set()
    unique = []
    for ex in examples:
        key = (ex["question"], ex["sql"])
        if key not in seen:
            seen.add(key)
            unique.append(ex)

    while len(unique) < n_train + n_held:
        unique.append(random.choice(unique))

    train = unique[:n_train]
    held = unique[n_train:n_train + n_held]

    (RAW / "train.json").write_text(json.dumps(train, indent=2, ensure_ascii=False))
    (RAW / "held_out.json").write_text(json.dumps(held, indent=2, ensure_ascii=False))
    print(f"Wrote {len(train)} train + {len(held)} held-out examples")
    return train, held


if __name__ == "__main__":
    print("Building synthetic Kenyan SME dataset...")
    create_db()
    generate_examples(n_train=400, n_held=80)
    print("Done. You can now run training.")
