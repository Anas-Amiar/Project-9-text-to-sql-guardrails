"""Seeds a small e-commerce SQLite database: customers, products, orders."""

import sqlite3

SCHEMA = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    signup_date TEXT NOT NULL
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_usd REAL NOT NULL
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    order_date TEXT NOT NULL
);
"""

CUSTOMERS = [
    (1, "Alice Martin", "France", "2024-01-15"),
    (2, "Bob Chen", "USA", "2024-02-20"),
    (3, "Carla Diaz", "Spain", "2024-03-05"),
    (4, "David Kim", "USA", "2024-03-22"),
    (5, "Emma Watson", "UK", "2024-04-10"),
    (6, "Farid Alaoui", "Morocco", "2024-05-01"),
]

PRODUCTS = [
    (1, "Laptop Pro", "electronics", 1299.00),
    (2, "Wireless Mouse", "electronics", 29.99),
    (3, "Standing Desk", "furniture", 449.00),
    (4, "Office Chair", "furniture", 289.00),
    (5, "USB-C Hub", "electronics", 59.99),
]

ORDERS = [
    (1, 1, 1, 1, "2024-05-02"), (2, 1, 2, 2, "2024-05-02"),
    (3, 2, 3, 1, "2024-05-10"), (4, 3, 1, 1, "2024-05-15"),
    (5, 3, 5, 3, "2024-06-01"), (6, 4, 4, 2, "2024-06-05"),
    (7, 5, 2, 1, "2024-06-12"), (8, 6, 1, 1, "2024-06-20"),
    (9, 2, 5, 2, "2024-07-01"), (10, 4, 2, 4, "2024-07-03"),
]


def build_db(path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?)", CUSTOMERS)
    conn.executemany("INSERT INTO products VALUES (?,?,?,?)", PRODUCTS)
    conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", ORDERS)
    conn.commit()
    return conn
