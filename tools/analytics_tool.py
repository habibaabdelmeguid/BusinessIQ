from typing import Optional
from datetime import datetime
import os

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from database.sql_tool import execute_readonly_sql
from utils.config import resolve_project_path


class EmptyArgs(BaseModel):
    pass


class DateRangeArgs(BaseModel):
    start_date: Optional[str] = Field(
        default=None, description="Inclusive ISO date, for example 2017-01-01"
    )
    end_date: Optional[str] = Field(
        default=None, description="Inclusive ISO date, for example 2017-12-31"
    )


class LimitArgs(BaseModel):
    limit: int = Field(default=10, ge=1, le=100)


class DimensionDiscountArgs(BaseModel):
    dimension: str = Field(
        description="One of: category, sub_category, region, customer_segment"
    )
    value: str = Field(min_length=1, description="The exact value to filter")
    limit: int = Field(default=20, ge=1, le=100)


def _execute(db_path: str | None, sql: str, parameters: tuple = ()) -> list[dict]:
    resolved = db_path or os.getenv("DATABASE_PATH", "data/processed/businessiq.sqlite")
    return execute_readonly_sql(str(resolve_project_path(resolved)), sql, parameters)


@tool(args_schema=EmptyArgs)
def get_total_sales_and_profit(db_path: str | None = None) -> dict:
    """Return total sales, total profit, and profit margin from the database."""
    rows = _execute(
        db_path,
        "SELECT ROUND(SUM(sales), 4) AS total_sales, "
        "ROUND(SUM(profit), 4) AS total_profit FROM sales",
    )
    row = rows[0]
    total_sales = float(row["total_sales"] or 0)
    total_profit = float(row["total_profit"] or 0)
    return {
        **row,
        "profit_margin": round(total_profit / total_sales, 6) if total_sales else None,
    }


@tool(args_schema=EmptyArgs)
def get_profit_margin(db_path: str | None = None) -> dict:
    """Calculate overall profit margin as total profit divided by total sales."""
    rows = _execute(
        db_path,
        "SELECT SUM(sales) AS total_sales, SUM(profit) AS total_profit FROM sales",
    )
    total_sales = float(rows[0]["total_sales"] or 0)
    total_profit = float(rows[0]["total_profit"] or 0)
    return {
        "total_sales": round(total_sales, 4),
        "total_profit": round(total_profit, 4),
        "profit_margin": round(total_profit / total_sales, 6) if total_sales else None,
        "profit_margin_percent": (
            round(total_profit / total_sales * 100, 2) if total_sales else None
        ),
    }


@tool(args_schema=EmptyArgs)
def get_unique_order_count(db_path: str | None = None) -> dict:
    """Count distinct order IDs, never counting multiple items in one order."""
    rows = _execute(
        db_path,
        "SELECT COUNT(DISTINCT order_id) AS unique_orders FROM sales",
    )
    return rows[0]


@tool(args_schema=EmptyArgs)
def get_average_order_value(db_path: str | None = None) -> dict:
    """Calculate average order value using one sales total per distinct order ID."""
    rows = _execute(
        db_path,
        """
        WITH order_totals AS (
            SELECT order_id, SUM(sales) AS order_sales
            FROM sales
            GROUP BY order_id
        )
        SELECT ROUND(AVG(order_sales), 4) AS average_order_value,
               COUNT(*) AS unique_orders
        FROM order_totals
        """,
    )
    return rows[0]


@tool(args_schema=DateRangeArgs)
def get_sales_profit_growth(
    db_path: str | None = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """Compare sales and profit across the first and second halves of a date range."""
    date_filter = ""
    parameters: tuple = ()
    if start_date and end_date:
        try:
            datetime.strptime(start_date, "%Y-%m-%d")
            datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError as error:
            raise ValueError("Dates must use ISO format YYYY-MM-DD") from error
        if end_date < "2014-01-03" or start_date > "2017-12-30":
            return {"error": "The requested period is outside the available 2014-01-03 to 2017-12-30 dataset range"}
        date_filter = " WHERE order_date BETWEEN ? AND ?"
        parameters = (start_date, end_date)
    elif start_date or end_date:
        raise ValueError("Provide both start_date and end_date, or neither")

    rows = _execute(
        db_path,
        "SELECT MIN(order_date) AS min_date, MAX(order_date) AS max_date "
        "FROM sales" + date_filter,
        parameters,
    )
    minimum = start_date or rows[0]["min_date"]
    maximum = end_date or rows[0]["max_date"]
    if not minimum or not maximum:
        return {"error": "No dated sales records are available"}

    first = datetime.strptime(minimum, "%Y-%m-%d")
    last = datetime.strptime(maximum, "%Y-%m-%d")
    midpoint = (first + (last - first) / 2).strftime("%Y-%m-%d")

    comparison = _execute(
        db_path,
        """
        WITH bounds AS (
            SELECT
                date(?) AS first_start,
                date(?) AS midpoint,
                date(?) AS second_end
        ),
        totals AS (
            SELECT
                SUM(CASE WHEN s.order_date <= b.midpoint THEN s.sales ELSE 0 END) AS first_sales,
                SUM(CASE WHEN s.order_date <= b.midpoint THEN s.profit ELSE 0 END) AS first_profit,
                SUM(CASE WHEN s.order_date > b.midpoint THEN s.sales ELSE 0 END) AS second_sales,
                SUM(CASE WHEN s.order_date > b.midpoint THEN s.profit ELSE 0 END) AS second_profit
            FROM sales s CROSS JOIN bounds b
            WHERE s.order_date BETWEEN b.first_start AND b.second_end
        )
        SELECT * FROM totals
        """,
        (minimum, midpoint, maximum),
    )

    row = comparison[0]
    first_sales = float(row["first_sales"] or 0)
    second_sales = float(row["second_sales"] or 0)
    first_profit = float(row["first_profit"] or 0)
    second_profit = float(row["second_profit"] or 0)

    def growth(first: float, second: float) -> Optional[float]:
        if first == 0:
            return None
        return round((second - first) / first * 100, 2)

    return {
        "start_date": minimum,
        "end_date": maximum,
        "midpoint": midpoint,
        "first_period_sales": round(first_sales, 4),
        "second_period_sales": round(second_sales, 4),
        "sales_growth_percent": growth(first_sales, second_sales),
        "first_period_profit": round(first_profit, 4),
        "second_period_profit": round(second_profit, 4),
        "profit_growth_percent": growth(first_profit, second_profit),
    }


@tool(args_schema=LimitArgs)
def get_region_performance(db_path: str | None = None, limit: int = 10) -> list[dict]:
    """Rank regions by total sales and profit."""
    return _execute(
        db_path,
        """
        SELECT region,
               ROUND(SUM(sales), 4) AS total_sales,
               ROUND(SUM(profit), 4) AS total_profit,
               ROUND(SUM(profit) / NULLIF(SUM(sales), 0), 6) AS profit_margin
        FROM sales
        GROUP BY region
        ORDER BY total_sales DESC
        LIMIT ?
        """,
        (limit,),
    )


@tool(args_schema=LimitArgs)
def get_category_performance(db_path: str | None = None, limit: int = 10) -> list[dict]:
    """Rank or inspect product categories by sales and profit."""
    return _execute(
        db_path,
        """
        SELECT category,
               ROUND(SUM(sales), 4) AS total_sales,
               ROUND(SUM(profit), 4) AS total_profit,
               ROUND(SUM(profit) / NULLIF(SUM(sales), 0), 6) AS profit_margin
        FROM sales
        GROUP BY category
        ORDER BY total_sales DESC
        LIMIT ?
        """,
        (limit,),
    )


@tool(args_schema=LimitArgs)
def get_segment_performance(db_path: str | None = None, limit: int = 10) -> list[dict]:
    """Rank customer segments by sales and profit."""
    return _execute(
        db_path,
        """
        SELECT customer_segment,
               ROUND(SUM(sales), 4) AS total_sales,
               ROUND(SUM(profit), 4) AS total_profit,
               ROUND(SUM(profit) / NULLIF(SUM(sales), 0), 6) AS profit_margin
        FROM sales
        GROUP BY customer_segment
        ORDER BY total_sales DESC
        LIMIT ?
        """,
        (limit,),
    )


@tool(args_schema=EmptyArgs)
def get_discount_profitability(db_path: str | None = None) -> list[dict]:
    """Aggregate sales and profit by discount level to investigate associations."""
    return _execute(
        db_path,
        """
        SELECT discount,
               ROUND(SUM(sales), 4) AS total_sales,
               ROUND(SUM(profit), 4) AS total_profit,
               ROUND(SUM(profit) / NULLIF(SUM(sales), 0), 6) AS profit_margin,
               COUNT(*) AS item_rows
        FROM sales
        GROUP BY discount
        ORDER BY discount
        """,
    )


@tool(args_schema=DimensionDiscountArgs)
def get_dimension_discount_profitability(
    db_path: str | None = None,
    dimension: str = "category",
    value: str = "",
    limit: int = 20,
) -> list[dict]:
    """Analyze discount and profitability within an exact business dimension value."""
    allowed = {
        "category": "category",
        "sub_category": "sub_category",
        "region": "region",
        "customer_segment": "customer_segment",
    }
    if dimension not in allowed:
        raise ValueError("dimension must be category, sub_category, region, or customer_segment")
    column = allowed[dimension]
    return _execute(
        db_path,
        f"""
        SELECT discount,
               ROUND(SUM(sales), 4) AS total_sales,
               ROUND(SUM(profit), 4) AS total_profit,
               ROUND(SUM(profit) / NULLIF(SUM(sales), 0), 6) AS profit_margin,
               COUNT(*) AS item_rows
        FROM sales
        WHERE {column} = ?
        GROUP BY discount
        ORDER BY discount
        LIMIT ?
        """,
        (value, limit),
    )


@tool(args_schema=LimitArgs)
def get_loss_making_products(db_path: str | None = None, limit: int = 20) -> list[dict]:
    """List products with negative total profit, ordered by loss size."""
    return _execute(
        db_path,
        """
        SELECT product_name,
               ROUND(SUM(sales), 4) AS total_sales,
               ROUND(SUM(profit), 4) AS total_profit,
               ROUND(SUM(profit) / NULLIF(SUM(sales), 0), 6) AS profit_margin
        FROM sales
        GROUP BY product_name
        HAVING SUM(profit) < 0
        ORDER BY total_profit ASC
        LIMIT ?
        """,
        (limit,),
    )
