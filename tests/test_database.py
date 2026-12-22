from pathlib import Path

from database.db_manager import connect_readonly
from database.ingestion import ingest_csv


def test_ingestion_populates_database(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"

    report = ingest_csv(source, database)

    assert report["database_rows"] == 9994
    assert report["unique_order_ids"] == 5009
    assert report["duplicate_order_ids_with_distinct_items"] == 4985
    assert report["date_range"]["order_date_min"] == "2014-01-03"
    assert report["date_range"]["order_date_max"] == "2017-12-30"


def test_rerunning_ingestion_is_idempotent(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"

    ingest_csv(source, database)
    second_report = ingest_csv(source, database)

    assert second_report["database_rows"] == 9994


def test_read_only_connection_rejects_writes(tmp_path: Path):
    source = Path(__file__).resolve().parents[1] / "Sample - Superstore.csv"
    database = tmp_path / "businessiq.sqlite"
    ingest_csv(source, database)

    connection = connect_readonly(database)
    try:
        try:
            connection.execute("DELETE FROM sales")
        except Exception as error:
            assert "readonly" in str(error).lower() or "query_only" in str(error).lower()
        else:
            raise AssertionError("Read-only connection accepted a write")
    finally:
        connection.close()
