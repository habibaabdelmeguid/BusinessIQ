import json
import sqlite3
import argparse
from pathlib import Path
from typing import Any

import pandas as pd

from database.db_manager import create_database


SOURCE_COLUMNS = {
    "Row ID": "row_id",
    "Order ID": "order_id",
    "Order Date": "order_date",
    "Ship Date": "ship_date",
    "Ship Mode": "ship_mode",
    "Segment": "customer_segment",
    "Country": "country",
    "City": "city",
    "State": "state",
    "Postal Code": "postal_code",
    "Region": "region",
    "Product ID": "product_id",
    "Category": "category",
    "Sub-Category": "sub_category",
    "Product Name": "product_name",
    "Sales": "sales",
    "Quantity": "quantity",
    "Discount": "discount",
    "Profit": "profit",
}

REQUIRED_COLUMNS = set(SOURCE_COLUMNS)


def read_csv_with_fallback(csv_path: str | Path) -> pd.DataFrame:
    path = Path(csv_path)
    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "cp1252", "latin1"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError as error:
            last_error = error
    if last_error is not None:
        raise last_error
    raise ValueError("CSV could not be read")


def clean_dataset(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    missing_source = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing_source:
        raise ValueError(f"Missing required dataset columns: {', '.join(missing_source)}")

    original_rows = len(frame)
    original_duplicates = int(frame.duplicated().sum())
    cleaned = frame[list(SOURCE_COLUMNS)].rename(columns=SOURCE_COLUMNS).copy()

    for column in ("order_date", "ship_date"):
        cleaned[column] = pd.to_datetime(cleaned[column], format="%m/%d/%Y", errors="coerce")

    for column in ("row_id", "quantity"):
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")
    for column in ("sales", "discount", "profit"):
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")

    cleaned["postal_code"] = cleaned["postal_code"].astype("string")
    cleaned["row_id"] = cleaned["row_id"].astype("Int64")
    cleaned["quantity"] = cleaned["quantity"].astype("Int64")

    invalid_dates = int(cleaned[["order_date", "ship_date"]].isna().any(axis=1).sum())
    invalid_numeric = int(cleaned[["row_id", "quantity", "sales", "discount", "profit"]].isna().any(axis=1).sum())
    cleaned = cleaned.dropna(
        subset=[
            "row_id",
            "order_id",
            "order_date",
            "ship_date",
            "sales",
            "quantity",
            "discount",
            "profit",
        ]
    )

    if cleaned["row_id"].duplicated().any():
        raise ValueError("Row ID values must be unique; duplicate Row IDs cannot be safely reconciled")

    duplicate_order_ids = int(cleaned["order_id"].duplicated().sum())
    cleaned["sales"] = cleaned["sales"].astype(float)
    cleaned["discount"] = cleaned["discount"].astype(float)
    cleaned["profit"] = cleaned["profit"].astype(float)
    cleaned["row_id"] = cleaned["row_id"].astype(int)
    cleaned["quantity"] = cleaned["quantity"].astype(int)

    report = {
        "original_rows": original_rows,
        "original_duplicate_rows": original_duplicates,
        "rows_after_cleaning": len(cleaned),
        "missing_rows_by_source_column": {
            column: int(frame[column].isna().sum()) for column in SOURCE_COLUMNS
        },
        "invalid_date_rows_removed": invalid_dates,
        "invalid_numeric_rows_removed": invalid_numeric,
        "duplicate_order_ids_with_distinct_items": duplicate_order_ids,
        "duplicate_order_ids_are_preserved": True,
        "unique_order_ids": int(cleaned["order_id"].nunique()),
        "unique_row_ids": int(cleaned["row_id"].nunique()),
        "date_range": {
            "order_date_min": cleaned["order_date"].min().strftime("%Y-%m-%d"),
            "order_date_max": cleaned["order_date"].max().strftime("%Y-%m-%d"),
            "ship_date_min": cleaned["ship_date"].min().strftime("%Y-%m-%d"),
            "ship_date_max": cleaned["ship_date"].max().strftime("%Y-%m-%d"),
        },
    }
    return cleaned, report


def ingest_csv(csv_path: str | Path, db_path: str | Path) -> dict[str, Any]:
    csv_path = Path(csv_path)
    db_path = create_database(db_path)
    frame = read_csv_with_fallback(csv_path)
    cleaned, report = clean_dataset(frame)

    connection = sqlite3.connect(db_path)
    try:
        connection.execute("BEGIN")
        source_row_ids = tuple(cleaned["row_id"].tolist())
        placeholders = ",".join("?" for _ in source_row_ids)
        if placeholders:
            connection.execute(
                f"DELETE FROM sales WHERE row_id NOT IN ({placeholders})",
                source_row_ids,
            )

        records = []
        for row in cleaned.itertuples(index=False):
            records.append(
                (
                    row.row_id,
                    row.order_id,
                    row.order_date.strftime("%Y-%m-%d"),
                    row.ship_date.strftime("%Y-%m-%d"),
                    row.ship_mode,
                    row.customer_segment,
                    row.country,
                    row.city,
                    row.state,
                    str(row.postal_code) if pd.notna(row.postal_code) else None,
                    row.region,
                    row.product_id,
                    row.category,
                    row.sub_category,
                    row.product_name,
                    row.sales,
                    row.quantity,
                    row.discount,
                    row.profit,
                )
            )

        connection.executemany(
            """
            INSERT INTO sales (
                row_id, order_id, order_date, ship_date, ship_mode,
                customer_segment, country, city, state, postal_code, region,
                product_id, category, sub_category, product_name,
                sales, quantity, discount, profit
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(row_id) DO UPDATE SET
                order_id=excluded.order_id,
                order_date=excluded.order_date,
                ship_date=excluded.ship_date,
                ship_mode=excluded.ship_mode,
                customer_segment=excluded.customer_segment,
                country=excluded.country,
                city=excluded.city,
                state=excluded.state,
                postal_code=excluded.postal_code,
                region=excluded.region,
                product_id=excluded.product_id,
                category=excluded.category,
                sub_category=excluded.sub_category,
                product_name=excluded.product_name,
                sales=excluded.sales,
                quantity=excluded.quantity,
                discount=excluded.discount,
                profit=excluded.profit
            """,
            records,
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    report["database_path"] = str(db_path)
    report["database_rows"] = count_database_rows(db_path)
    return report


def count_database_rows(db_path: str | Path) -> int:
    connection = sqlite3.connect(db_path)
    try:
        return int(connection.execute("SELECT COUNT(*) FROM sales").fetchone()[0])
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clean the Sample Superstore CSV and load it into SQLite."
    )
    parser.add_argument(
        "--csv",
        default="Sample - Superstore.csv",
        help="Path to the local source CSV (default: Sample - Superstore.csv)",
    )
    parser.add_argument(
        "--database",
        default="data/processed/businessiq.sqlite",
        help="Output SQLite file (default: data/processed/businessiq.sqlite)",
    )
    args = parser.parse_args()
    print(json.dumps(ingest_csv(args.csv, args.database), indent=2))


if __name__ == "__main__":
    main()
