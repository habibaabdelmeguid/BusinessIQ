from typing import Optional
import os

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from database.sql_tool import execute_readonly_sql
from utils.config import resolve_project_path


class SchemaArgs(BaseModel):
    pass


class SQLArgs(BaseModel):
    sql: str = Field(
        min_length=1,
        description="One read-only SELECT or WITH SQL statement for the approved sales table.",
    )
    limit: Optional[int] = Field(default=100, ge=1, le=1000)


SCHEMA_DESCRIPTION = (
    "Table: sales\n"
    "Columns:\n"
    "- row_id INTEGER PRIMARY KEY: unique source record\n"
    "- order_id TEXT: order identifier; use COUNT(DISTINCT order_id) for order counts\n"
    "- order_date TEXT ISO YYYY-MM-DD\n"
    "- ship_date TEXT ISO YYYY-MM-DD\n"
    "- ship_mode TEXT\n"
    "- customer_segment TEXT\n"
    "- country TEXT\n"
    "- city TEXT\n"
    "- state TEXT\n"
    "- postal_code TEXT\n"
    "- region TEXT\n"
    "- product_id TEXT\n"
    "- category TEXT\n"
    "- sub_category TEXT\n"
    "- product_name TEXT\n"
    "- sales REAL: item-level sales value\n"
    "- quantity INTEGER\n"
    "- discount REAL\n"
    "- profit REAL: item-level profit value\n"
)


@tool(args_schema=SchemaArgs)
def get_database_schema(db_path: str | None = None) -> dict:
    """Retrieve the approved database schema and metric definitions."""
    return {
        "approved_tables": ["sales"],
        "date_range": {
            "order_date": ["2014-01-03", "2017-12-30"],
            "ship_date": ["2014-01-07", "2018-01-05"],
        },
        "schema": SCHEMA_DESCRIPTION,
        "metric_definitions": {
            "profit_margin": "SUM(profit) / SUM(sales)",
            "unique_orders": "COUNT(DISTINCT order_id)",
            "average_order_value": "AVG(SUM(sales) per distinct order_id)",
        },
    }


@tool(args_schema=SQLArgs)
def execute_approved_sql(db_path: str | None = None, sql: str = "", limit: int = 100) -> list[dict]:
    """Execute one validated, read-only SQL query against the approved sales table."""
    resolved = db_path or os.getenv("DATABASE_PATH", "data/processed/businessiq.sqlite")
    return execute_readonly_sql(str(resolve_project_path(resolved)), sql, max_rows=limit)
