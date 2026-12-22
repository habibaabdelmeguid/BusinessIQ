from pathlib import Path

from database.ingestion import ingest_csv
from database.sql_tool import execute_readonly_sql
from tools.analytics_tool import (
    get_average_order_value,
    get_category_performance,
    get_loss_making_products,
    get_profit_margin,
    get_region_performance,
    get_total_sales_and_profit,
    get_unique_order_count,
    get_dimension_discount_profitability,
    get_sales_profit_growth,
)


def test_total_and_profit_match_independent_sql(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    expected = execute_readonly_sql(
        str(database),
        "SELECT SUM(sales) AS sales, SUM(profit) AS profit FROM sales",
    )[0]
    actual = get_total_sales_and_profit.invoke({"db_path": str(database)})

    assert abs(actual["total_sales"] - float(expected["sales"])) < 0.0001
    assert abs(actual["total_profit"] - float(expected["profit"])) < 0.0001


def test_profit_margin_uses_total_ratio(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    actual = get_profit_margin.invoke({"db_path": str(database)})
    totals = execute_readonly_sql(
        str(database),
        "SELECT SUM(sales) AS sales, SUM(profit) AS profit FROM sales",
    )[0]
    expected = float(totals["profit"]) / float(totals["sales"])

    assert abs(actual["profit_margin"] - expected) < 0.000001


def test_unique_orders_and_average_order_value(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    assert get_unique_order_count.invoke({"db_path": str(database)})["unique_orders"] == 5009
    actual = get_average_order_value.invoke({"db_path": str(database)})
    independent = execute_readonly_sql(
        str(database),
        "WITH o AS (SELECT order_id, SUM(sales) AS sales FROM sales GROUP BY order_id)"
        " SELECT AVG(sales) AS avg_value FROM o",
    )[0]
    assert abs(actual["average_order_value"] - float(independent["avg_value"])) < 0.0001


def test_region_category_and_loss_tools(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    regions = get_region_performance.invoke({"db_path": str(database), "limit": 10})
    categories = get_category_performance.invoke({"db_path": str(database), "limit": 10})
    losses = get_loss_making_products.invoke({"db_path": str(database), "limit": 100})

    assert regions[0]["region"] == "West"
    assert len(categories) == 3
    assert all(float(row["total_profit"]) < 0 for row in losses)


def test_dimension_discount_filter_is_independently_verified(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    actual = get_dimension_discount_profitability.invoke({
        "db_path": str(database),
        "dimension": "sub_category",
        "value": "Tables",
        "limit": 20,
    })
    independent = execute_readonly_sql(
        str(database),
        """
        SELECT discount,
               SUM(sales) AS total_sales,
               SUM(profit) AS total_profit
        FROM sales
        WHERE sub_category = 'Tables'
        GROUP BY discount
        ORDER BY discount
        """,
    )

    assert len(actual) == len(independent)
    assert actual[0]["discount"] == independent[0]["discount"]
    assert abs(actual[0]["total_sales"] - float(independent[0]["total_sales"])) < 0.0001


def test_growth_returns_no_data_outside_dataset_period(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    result = get_sales_profit_growth.invoke({
        "db_path": str(database),
        "start_date": "2024-01-01",
        "end_date": "2024-12-31",
    })

    assert "outside" in result["error"]
