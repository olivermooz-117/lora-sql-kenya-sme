"""Prompt templates for text-to-SQL (ChatML style for Qwen)."""

SCHEMA_TEXT = """Tables:
customers(id, name, phone, county)
products(id, name, unit_price, stock_quantity)
orders(id, customer_id, order_date, total_amount)
order_items(id, order_id, product_id, quantity, unit_price)

Write a single valid SQLite SELECT query. Do not explain."""


def build_prompt(question: str) -> str:
    """Full chat prompt for generation / training."""
    return (
        f"<|im_start|>system\nYou are a helpful SQL assistant for a small Kenyan retail business. "
        f"Given the schema, write only the SQL query.\n{SCHEMA_TEXT}<|im_end|>\n"
        f"<|im_start|>user\n{question}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )


def build_training_example(question: str, sql: str) -> str:
    """Complete example used for causal LM training (prompt + answer)."""
    return build_prompt(question) + sql + "<|im_end|>"