import re
import sqlite3
from typing import Iterable

from database.db_manager import APPROVED_TABLES, connect_readonly


WRITE_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|REPLACE|DROP|ALTER|CREATE|REINDEX|ATTACH|DETACH|VACUUM|PRAGMA)\b",
    re.IGNORECASE,
)
MULTI_STATEMENT_PATTERN = re.compile(r";(?=\s*\S)")


def validate_readonly_sql(sql: str) -> str:
    statement = sql.strip()
    if not statement:
        raise ValueError("SQL query cannot be empty")
    if MULTI_STATEMENT_PATTERN.search(statement):
        raise ValueError("Multiple SQL statements are not allowed")
    if WRITE_PATTERN.search(statement):
        raise ValueError("Only read-only SELECT or WITH queries are allowed")
    if not re.match(r"^\s*(SELECT|WITH)\b", statement, re.IGNORECASE):
        raise ValueError("Only SELECT or WITH queries are allowed")

    cte_names = set(
        name.lower()
        for name in re.findall(
            r"(?:\bWITH|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(",
            statement,
            re.IGNORECASE,
        )
    )
    table_names = set(
        re.findall(
            r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)",
            statement,
            re.IGNORECASE,
        )
    )
    table_names = {name.lower() for name in table_names} - cte_names
    unapproved = {name.lower() for name in table_names} - APPROVED_TABLES
    if unapproved:
        raise ValueError(f"Query references unapproved tables: {', '.join(sorted(unapproved))}")
    return statement


def execute_readonly_sql(
    db_path: str,
    sql: str,
    parameters: Iterable[object] = (),
    max_rows: int = 1000,
    timeout_seconds: int = 5,
) -> list[dict]:
    statement = validate_readonly_sql(sql)
    connection = connect_readonly(db_path)
    try:
        connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100_000)
        connection.execute(f"PRAGMA busy_timeout = {timeout_seconds * 1000}")
        cursor = connection.execute(statement, tuple(parameters))
        rows = cursor.fetchmany(max_rows + 1)
        if len(rows) > max_rows:
            raise ValueError(f"Query result exceeds the maximum row limit of {max_rows}")
        return [dict(row) for row in rows]
    finally:
        connection.close()
