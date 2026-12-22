import sqlite3
from pathlib import Path
from typing import Iterable


APPROVED_TABLES = frozenset({"sales"})


def create_database(db_path: str | Path) -> Path:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS sales (
                row_id INTEGER PRIMARY KEY,
                order_id TEXT NOT NULL,
                order_date TEXT NOT NULL,
                ship_date TEXT NOT NULL,
                ship_mode TEXT,
                customer_segment TEXT,
                country TEXT,
                city TEXT,
                state TEXT,
                postal_code TEXT,
                region TEXT,
                product_id TEXT,
                category TEXT,
                sub_category TEXT,
                product_name TEXT,
                sales REAL NOT NULL,
                quantity INTEGER NOT NULL,
                discount REAL NOT NULL,
                profit REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sales_order_id ON sales(order_id);
            CREATE INDEX IF NOT EXISTS idx_sales_order_date ON sales(order_date);
            CREATE INDEX IF NOT EXISTS idx_sales_region ON sales(region);
            CREATE INDEX IF NOT EXISTS idx_sales_category ON sales(category);
            CREATE INDEX IF NOT EXISTS idx_sales_sub_category ON sales(sub_category);
            CREATE INDEX IF NOT EXISTS idx_sales_segment ON sales(customer_segment);
            CREATE INDEX IF NOT EXISTS idx_sales_product_id ON sales(product_id);
            """
        )
        connection.commit()
    finally:
        connection.close()
    return path


def connect_readonly(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Database does not exist: {path}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def query_table(db_path: str | Path, sql: str, parameters: Iterable[object] = ()) -> list[dict]:
    connection = connect_readonly(db_path)
    try:
        cursor = connection.execute(sql, tuple(parameters))
        return [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()
