"""Prompt templates for text-to-SQL (ChatML style for Qwen)."""

SCHEMA_TEXT = """Tables:
customers(id, name, phone, county)
products(id, name, unit_price, stock_quantity)
orders(id, customer_id, order_date, total_amount)
order_items(id, order_id, product_id, quantity, unit_price)

Write a single valid SQLite SELECT query. Do not explain."""

SYSTEM_TEXT = (
    "You are a helpful SQL assistant for a small Kenyan retail business. "
    f"Given the schema, write only the SQL query.\n{SCHEMA_TEXT}"
)


def build_prompt(question: str, shots=()) -> str:
    """Chat prompt for generation / training.

    `shots` is an optional sequence of {"question", "sql"} dicts rendered as
    earlier user/assistant turns (few-shot baseline). Training uses none.
    """
    text = f"<|im_start|>system\n{SYSTEM_TEXT}<|im_end|>\n"
    for ex in shots:
        text += (
            f"<|im_start|>user\n{ex['question']}<|im_end|>\n"
            f"<|im_start|>assistant\n{ex['sql']}<|im_end|>\n"
        )
    return text + f"<|im_start|>user\n{question}<|im_end|>\n<|im_start|>assistant\n"


def build_training_example(question: str, sql: str) -> str:
    """Prompt + answer as one string (kept for reference / debugging)."""
    return build_prompt(question) + sql + "<|im_end|>"
