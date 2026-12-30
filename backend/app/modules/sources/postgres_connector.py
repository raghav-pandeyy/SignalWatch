import time
from contextlib import contextmanager
from typing import Any

import psycopg

from app.core.config import get_settings
from app.modules.sources.security import validate_host_ssrf


@contextmanager
def open_readonly_pg_connection(config: dict[str, Any], password: str):
    """Open a short-lived, read-only PostgreSQL connection with SSRF & timeout guards."""
    settings = get_settings()
    host = str(config["host"])
    validate_host_ssrf(host)

    sslmode = str(config.get("sslmode") or ("require" if settings.APP_ENV == "production" else "prefer"))
    timeout_ms = int(settings.EXTERNAL_DB_TIMEOUT_MS)

    conn = psycopg.connect(
        host=host,
        port=int(config.get("port", 5432)),
        dbname=str(config["database"]),
        user=str(config["username"]),
        password=password,
        sslmode=sslmode,
        connect_timeout=5,
        autocommit=False,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(f"SET LOCAL statement_timeout = {timeout_ms}")
        yield conn
    finally:
        try:
            conn.rollback()
        finally:
            conn.close()


def test_postgres_connection(config: dict[str, Any], password: str) -> tuple[bool, str, float]:
    """Verify PostgreSQL connectivity using a read-only SELECT 1."""
    start = time.perf_counter()
    try:
        with open_readonly_pg_connection(config, password) as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return True, "Connection successful (read-only verified).", elapsed_ms
    except psycopg.OperationalError as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return False, f"Connection failed: {exc}", elapsed_ms
    except psycopg.Error as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return False, f"Database error: {exc}", elapsed_ms


def discover_postgres_tables(config: dict[str, Any], password: str) -> list[dict[str, Any]]:
    """Discover user schemas, tables, and columns via information_schema."""
    with open_readonly_pg_connection(config, password) as conn, conn.cursor() as cur:
        cur.execute(
            """
                SELECT
                    t.table_schema,
                    t.table_name,
                    c.column_name,
                    c.data_type,
                    c.is_nullable
                FROM information_schema.tables t
                JOIN information_schema.columns c
                    ON t.table_schema = c.table_schema
                    AND t.table_name = c.table_name
                WHERE t.table_type IN ('BASE TABLE', 'VIEW')
                  AND t.table_schema NOT IN ('pg_catalog', 'information_schema')
                ORDER BY t.table_schema, t.table_name, c.ordinal_position
                """
        )
        rows = cur.fetchall()

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for schema_name, table_name, column_name, data_type, is_nullable in rows:
        key = (schema_name, table_name)
        grouped.setdefault(key, []).append(
            {
                "name": column_name,
                "data_type": data_type,
                "is_nullable": is_nullable == "YES",
            }
        )

    return [
        {"schema_name": schema_name, "table_name": table_name, "columns": cols}
        for (schema_name, table_name), cols in grouped.items()
    ]
