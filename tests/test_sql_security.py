import pytest

from database.sql_tool import execute_readonly_sql, validate_readonly_sql


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM sales",
        "UPDATE sales SET sales = 0",
        "INSERT INTO sales(row_id) VALUES (1)",
        "DROP TABLE sales",
        "ALTER TABLE sales ADD COLUMN test TEXT",
        "SELECT * FROM sales; DELETE FROM sales",
        "SELECT * FROM sqlite_master",
    ],
)
def test_validate_rejects_unsafe_sql(sql: str):
    with pytest.raises(ValueError):
        validate_readonly_sql(sql)


def test_validates_approved_aggregation(tmp_path):
    from database.ingestion import ingest_csv
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    rows = execute_readonly_sql(
        str(database),
        "SELECT SUM(sales) AS total_sales, SUM(profit) AS total_profit FROM sales",
    )
    assert len(rows) == 1
    assert rows[0]["total_sales"] > 0
    assert isinstance(rows[0]["total_profit"], float)
