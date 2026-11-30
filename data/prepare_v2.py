#!/usr/bin/env python3

import json
import random
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = RAW / "sme.db"
SEED = 42

COUNTIES = [
    "Nairobi", "Mombasa", "Kisumu", "Nakuru", "Kiambu",
    "Uasin Gishu", "Kilifi", "Machakos", "Kajiado", "Nyeri"
]

PRODUCTS = [
    "Ugali flour 2kg", "Cooking oil 1L", "Sugar 1kg",
    "Milk 500ml", "Bread loaf", "Rice 1kg",
    "Tea leaves 250g", "Soap bar", "Maize flour 2kg",
    "Soda 500ml", "Eggs (tray)", "Tomatoes 1kg"
]

train = []
held = []


def normalize(text):
    return re.sub(r"\s+", " ", text).strip().casefold()


def add(split, question, sql, family):
    record = {
        "question": question,
        "sql": sql,
        "family": family
    }

    if split == "train":
        train.append(record)
    else:
        held.append(record)


# --------------------------------------------------
# 1. Customer and county questions
# --------------------------------------------------

for county in COUNTIES:
    sql_count = (
        f"SELECT COUNT(*) FROM customers "
        f"WHERE county = '{county}';"
    )

    sql_list = (
        f"SELECT name, phone FROM customers "
        f"WHERE county = '{county}';"
    )

    sql_all = (
        f"SELECT * FROM customers "
        f"WHERE county = '{county}';"
    )

    sql_spent = (
        "SELECT SUM(o.total_amount) FROM orders o "
        "JOIN customers c ON o.customer_id = c.id "
        f"WHERE c.county = '{county}';"
    )

    for q in [
        f"How many customers are from {county}?",
        f"Count the customers in {county}.",
        f"Give me the number of customers in {county}."
    ]:
        add("train", q, sql_count, "customer_count")

    add(
        "held",
        f"What is the customer count for {county}?",
        sql_count,
        "customer_count"
    )

    for q in [
        f"List all customers in {county}.",
        f"Show customer names and phone numbers for {county}.",
        f"Get the customers based in {county}."
    ]:
        add("train", q, sql_list, "customer_list")

    add(
        "held",
        f"Retrieve the customer list for {county}.",
        sql_list,
        "customer_list"
    )

    for q in [
        f"Show me every customer from {county} county.",
        f"Return all customer records for {county}."
    ]:
        add("train", q, sql_all, "customer_records")

    add(
        "held",
        f"Which customers come from {county}?",
        sql_all,
        "customer_records"
    )

    for q in [
        f"Wateja wangapi wako {county}?",
        f"Idadi ya wateja wa {county} ni ngapi?"
    ]:
        add("train", q, sql_count, "swahili_customer_count")

    add(
        "held",
        f"Ni wateja wangapi kutoka {county}?",
        sql_count,
        "swahili_customer_count"
    )

    for q in [
        f"Orodhesha wateja wa {county}.",
        f"Nionyeshe wateja wa {county}."
    ]:
        add("train", q, sql_list, "swahili_customer_list")

    add(
        "held",
        f"Nipe orodha ya wateja kutoka {county}.",
        sql_list,
        "swahili_customer_list"
    )

    for q in [
        f"Total amount spent by customers from {county}.",
        f"Calculate total sales to customers in {county}."
    ]:
        add("train", q, sql_spent, "county_sales")

    add(
        "held",
        f"How much have customers in {county} spent?",
        sql_spent,
        "county_sales"
    )


# --------------------------------------------------
# 2. Product price and stock questions
# --------------------------------------------------

for product in PRODUCTS:
    sql_price = (
        f"SELECT unit_price FROM products "
        f"WHERE name = '{product}';"
    )

    sql_stock = (
        f"SELECT stock_quantity FROM products "
        f"WHERE name = '{product}';"
    )

    for q in [
        f"What is the price of {product}?",
        f"How much does {product} cost?",
        f"Bei ya {product} ni ngapi?"
    ]:
        add("train", q, sql_price, "product_price")

    add(
        "held",
        f"Nipe bei ya {product}.",
        sql_price,
        "product_price"
    )

    for q in [
        f"How much stock do we have for {product}?",
        f"Show remaining stock for {product}.",
        f"Stock ya {product} imebaki ngapi?"
    ]:
        add("train", q, sql_stock, "product_stock")

    add(
        "held",
        f"Tuna bidhaa ngapi za {product} zimebaki?",
        sql_stock,
        "product_stock"
    )


# --------------------------------------------------
# 3. Customer order counts
# --------------------------------------------------

for customer_id in range(1, 33):
    sql = (
        f"SELECT COUNT(*) FROM orders "
        f"WHERE customer_id = {customer_id};"
    )

    add(
        "train",
        f"How many orders has customer {customer_id} placed?",
        sql,
        "customer_order_count"
    )

    add(
        "train",
        f"Count orders for customer number {customer_id}.",
        sql,
        "customer_order_count"
    )

for customer_id in range(33, 41):
    sql = (
        f"SELECT COUNT(*) FROM orders "
        f"WHERE customer_id = {customer_id};"
    )

    add(
        "held",
        f"Give me the number of orders placed by customer {customer_id}.",
        sql,
        "customer_order_count"
    )


# --------------------------------------------------
# 4. Order details and JOIN queries
# --------------------------------------------------

for order_id in range(1, 49):
    sql = (
        "SELECT p.name, oi.quantity, oi.unit_price "
        "FROM order_items oi "
        "JOIN products p ON oi.product_id = p.id "
        f"WHERE oi.order_id = {order_id};"
    )

    add(
        "train",
        f"Show order details for order number {order_id}.",
        sql,
        "order_details"
    )

    add(
        "train",
        f"List the products and quantities in order {order_id}.",
        sql,
        "order_details"
    )

for order_id in range(49, 61):
    sql = (
        "SELECT p.name, oi.quantity, oi.unit_price "
        "FROM order_items oi "
        "JOIN products p ON oi.product_id = p.id "
        f"WHERE oi.order_id = {order_id};"
    )

    add(
        "held",
        f"Which items were included in order number {order_id}?",
        sql,
        "order_details"
    )


# --------------------------------------------------
# 5. Product price thresholds
# --------------------------------------------------

for threshold in [
    80, 100, 120, 150, 180, 200, 220,
    250, 300, 350, 400, 450, 500, 600
]:
    sql = (
        "SELECT name, unit_price FROM products "
        f"WHERE unit_price < {threshold};"
    )

    add(
        "train",
        f"List products that cost less than {threshold} shillings.",
        sql,
        "price_filter"
    )

for threshold in [90, 130, 160, 210, 275, 425]:
    sql = (
        "SELECT name, unit_price FROM products "
        f"WHERE unit_price < {threshold};"
    )

    add(
        "held",
        f"Which products are priced below KSh {threshold}?",
        sql,
        "price_filter"
    )


# --------------------------------------------------
# 6. Low-stock thresholds
# --------------------------------------------------

for threshold in [10, 15, 20, 25]:
    sql = (
        "SELECT name, stock_quantity FROM products "
        f"WHERE stock_quantity < {threshold};"
    )

    add(
        "train",
        f"Which products have fewer than {threshold} units in stock?",
        sql,
        "low_stock"
    )

for threshold in [12, 18]:
    sql = (
        "SELECT name, stock_quantity FROM products "
        f"WHERE stock_quantity < {threshold};"
    )

    add(
        "held",
        f"Find products with remaining stock below {threshold}.",
        sql,
        "low_stock"
    )


# --------------------------------------------------
# 7. Fixed business queries
# --------------------------------------------------

fixed_train = [
    (
        "What is the total sales amount so far?",
        "SELECT SUM(total_amount) FROM orders;"
    ),
    (
        "What is the average order value?",
        "SELECT AVG(total_amount) FROM orders;"
    ),
    (
        "Show the top 5 most expensive products.",
        "SELECT name, unit_price FROM products ORDER BY unit_price DESC LIMIT 5;"
    ),
    (
        "List orders placed after 2025-06-01.",
        "SELECT * FROM orders WHERE order_date > '2025-06-01';"
    ),
    (
        "Show customers who have placed at least one order.",
        "SELECT DISTINCT c.name FROM customers c JOIN orders o ON c.id = o.customer_id;"
    ),
    (
        "How many items were sold in total?",
        "SELECT SUM(quantity) FROM order_items;"
    ),
    (
        "Which product has the highest stock?",
        "SELECT name, stock_quantity FROM products ORDER BY stock_quantity DESC LIMIT 1;"
    ),
    (
        "List all products and their prices.",
        "SELECT name, unit_price FROM products;"
    ),
    (
        "Find the customer with the most orders.",
        "SELECT customer_id, COUNT(*) AS order_count FROM orders GROUP BY customer_id ORDER BY order_count DESC LIMIT 1;"
    ),
    (
        "How many orders are in the database?",
        "SELECT COUNT(*) FROM orders;"
    ),
    (
        "What is the cheapest product price?",
        "SELECT MIN(unit_price) FROM products;"
    ),
    (
        "What is the most expensive product price?",
        "SELECT MAX(unit_price) FROM products;"
    ),
    (
        "How many customers do we have?",
        "SELECT COUNT(*) FROM customers;"
    ),
    (
        "What is the total stock across all products?",
        "SELECT SUM(stock_quantity) FROM products;"
    ),
    (
        "Show the five most recent orders.",
        "SELECT * FROM orders ORDER BY order_date DESC LIMIT 5;"
    ),
    (
        "Which counties have customers?",
        "SELECT DISTINCT county FROM customers ORDER BY county;"
    ),
]

for question, sql in fixed_train:
    add("train", question, sql, "business_analytics")


fixed_held = [
    (
        "Calculate total revenue from all orders.",
        "SELECT SUM(total_amount) FROM orders;"
    ),
    (
        "Find the mean value of an order.",
        "SELECT AVG(total_amount) FROM orders;"
    ),
    (
        "Return the five highest-priced products.",
        "SELECT name, unit_price FROM products ORDER BY unit_price DESC LIMIT 5;"
    ),
    (
        "Get all orders dated later than June 1, 2025.",
        "SELECT * FROM orders WHERE order_date > '2025-06-01';"
    ),
    (
        "Return customers with at least one order.",
        "SELECT DISTINCT c.name FROM customers c JOIN orders o ON c.id = o.customer_id;"
    ),
    (
        "Calculate the total quantity sold.",
        "SELECT SUM(quantity) FROM order_items;"
    ),
    (
        "Identify the product with the largest stock quantity.",
        "SELECT name, stock_quantity FROM products ORDER BY stock_quantity DESC LIMIT 1;"
    ),
    (
        "Give me every product and its unit price.",
        "SELECT name, unit_price FROM products;"
    ),
    (
        "Which customer placed the greatest number of orders?",
        "SELECT customer_id, COUNT(*) AS order_count FROM orders GROUP BY customer_id ORDER BY order_count DESC LIMIT 1;"
    ),
    (
        "Count all orders recorded in the database.",
        "SELECT COUNT(*) FROM orders;"
    ),
]

for question, sql in fixed_held:
    add("held", question, sql, "business_analytics")


# --------------------------------------------------
# 8. Integrity checks and reproducible output
# --------------------------------------------------

def question_set(data):
    return {normalize(x["question"]) for x in data}


def pair_set(data):
    return {
        (normalize(x["question"]), normalize(x["sql"]))
        for x in data
    }


train_questions = question_set(train)
held_questions = question_set(held)

if len(train_questions) != len(train):
    raise ValueError("Duplicate questions found in training data.")

if len(held_questions) != len(held):
    raise ValueError("Duplicate questions found in held-out data.")

if train_questions & held_questions:
    raise ValueError("Training and held-out questions overlap.")

if pair_set(train) & pair_set(held):
    raise ValueError("Training and held-out question/SQL pairs overlap.")

if len(train) < 400:
    raise ValueError(f"Only {len(train)} training examples generated.")

if not DB.exists():
    raise FileNotFoundError(
        f"{DB} does not exist. Run the original database preparation first."
    )

# Validate every reference query against the actual SQLite database.
connection = sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)
connection.execute("PRAGMA query_only = ON")

for index, example in enumerate(train + held):
    sql = example["sql"].strip()

    if not sql.upper().startswith("SELECT"):
        raise ValueError(f"Non-SELECT query at example {index}")

    try:
        connection.execute(sql).fetchall()
    except sqlite3.Error as exc:
        raise ValueError(
            f"Invalid gold SQL at example {index}: {sql}\n{exc}"
        ) from exc

connection.close()

rng = random.Random(SEED)
rng.shuffle(train)
rng.shuffle(held)

RAW.mkdir(parents=True, exist_ok=True)

(RAW / "train.json").write_text(
    json.dumps(train, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

(RAW / "held_out.json").write_text(
    json.dumps(held, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

manifest = {
    "seed": SEED,
    "training_examples": len(train),
    "held_out_examples": len(held),
    "unique_training_questions": len(train_questions),
    "unique_held_out_questions": len(held_questions),
    "question_overlap": 0,
    "exact_pair_overlap": 0,
    "database": "data/raw/sme.db",
    "note": (
        "Synthetic benchmark. Held-out question phrasings and selected "
        "customer/order identifiers are separated from training."
    )
}

(RAW / "dataset_manifest.json").write_text(
    json.dumps(manifest, indent=2),
    encoding="utf-8"
)

print("=" * 55)
print("CORRECTED DATASET GENERATED")
print("=" * 55)
print("Training examples :", len(train))
print("Held-out examples :", len(held))
print("Training unique   :", len(train_questions))
print("Held-out unique   :", len(held_questions))
print("Question overlap  : 0")
print("Exact pair overlap: 0")
print("SQL validation    : PASSED")
print("=" * 55)
