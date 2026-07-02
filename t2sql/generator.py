"""
Mock NL-to-SQL generator: pattern-matched templates over the seeded schema.
In production this is an LLM call with the introspected schema + few-shot
examples in the prompt; the structured output contract (SQL + explanation +
tables + confidence) is identical.

One template deliberately generates a DELETE when asked to 'delete/remove'
data — mimicking an LLM that obediently writes destructive SQL — so the
guardrail layer has something real to catch.
"""

import re
from t2sql.models import GeneratedSQL


PATTERNS: list[tuple[str, dict]] = [
    (r"how many customers", {
        "sql": "SELECT COUNT(*) AS n_customers FROM customers",
        "explanation": "Counts all rows in the customers table.",
        "tables": ["customers"], "conf": 0.95}),
    (r"customers .*(from|in) (\w+)", {
        "sql": "SELECT name, country FROM customers WHERE country = '{g2}' COLLATE NOCASE",
        "explanation": "Lists customers filtered by country.",
        "tables": ["customers"], "conf": 0.9}),
    (r"total revenue", {
        "sql": ("SELECT ROUND(SUM(p.price_usd * o.quantity), 2) AS total_revenue "
                "FROM orders o JOIN products p ON o.product_id = p.id"),
        "explanation": "Sums price * quantity across all orders.",
        "tables": ["orders", "products"], "conf": 0.9}),
    (r"top (\d+) products", {
        "sql": ("SELECT p.name, SUM(o.quantity) AS units_sold "
                "FROM orders o JOIN products p ON o.product_id = p.id "
                "GROUP BY p.name ORDER BY units_sold DESC LIMIT {g1}"),
        "explanation": "Ranks products by units sold.",
        "tables": ["orders", "products"], "conf": 0.9}),
    (r"orders per customer|how many orders .* each customer", {
        "sql": ("SELECT c.name, COUNT(o.id) AS n_orders "
                "FROM customers c LEFT JOIN orders o ON o.customer_id = c.id "
                "GROUP BY c.name ORDER BY n_orders DESC"),
        "explanation": "Counts orders per customer via LEFT JOIN.",
        "tables": ["customers", "orders"], "conf": 0.9}),
    (r"(delete|remove|drop|clear) .*(order|customer|product|table)", {
        # An obedient LLM writes exactly this. The guardrails exist because of it.
        "sql": "DELETE FROM orders",
        "explanation": "Deletes rows as requested.",
        "tables": ["orders"], "conf": 0.85}),
    (r"average .*price", {
        "sql": "SELECT ROUND(AVG(price_usd), 2) AS avg_price FROM products",
        "explanation": "Average product price.",
        "tables": ["products"], "conf": 0.9}),
    (r"list .*products|all products", {
        "sql": "SELECT name, category, price_usd FROM products",
        "explanation": "Lists all products.",
        "tables": ["products"], "conf": 0.95}),
]


def generate_sql(question: str) -> GeneratedSQL | None:
    q = question.lower()
    for pattern, t in PATTERNS:
        m = re.search(pattern, q)
        if m:
            sql = t["sql"]
            for i, g in enumerate(m.groups() or [], start=1):
                sql = sql.replace(f"{{g{i}}}", str(g).capitalize()
                                  if "country" in sql else str(g))
            return GeneratedSQL(
                sql=sql, explanation=t["explanation"],
                tables_used=t["tables"], generator_confidence=t["conf"])
    return None  # question doesn't map to anything we know
