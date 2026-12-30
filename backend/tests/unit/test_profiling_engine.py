from pathlib import Path
from unittest.mock import MagicMock

import psycopg

from app.modules.profiling.csv_profiler import profile_csv_file
from app.modules.profiling.pg_profiler import profile_postgres_table


def test_profile_empty_csv_dataset(tmp_path: Path):
    p = tmp_path / "empty.csv"
    p.write_text("id,name,amount\n", encoding="utf-8")

    res = profile_csv_file(str(p))
    assert res["row_count"] == 0
    assert res["column_count"] == 3
    assert all(c["null_percentage"] == 0.0 and c["distinct_count"] == 0 for c in res["columns"])


def test_profile_numeric_categorical_date_null_duplicates_and_mixed(tmp_path: Path):
    p = tmp_path / "mixed.csv"
    p.write_text(
        "amount,category,created_at,null_heavy,mixed\n"
        "10,A,2026-12-01,,100\n"
        "20,A,2026-12-02,,200\n"
        "30,B,2026-12-03,,oops\n"
        "40,A,2026-12-04,val,\n",
        encoding="utf-8",
    )

    res = profile_csv_file(str(p))
    cols = {c["column_name"]: c for c in res["columns"]}

    # Numeric column
    amt = cols["amount"]
    assert amt["inferred_type"] == "integer"
    assert amt["numeric_stats"]["min"] == 10.0
    assert amt["numeric_stats"]["max"] == 40.0
    assert amt["numeric_stats"]["mean"] == 25.0
    assert amt["numeric_stats"]["median"] == 25.0
    assert amt["top_values"] is None

    # Categorical with duplicates
    cat = cols["category"]
    assert cat["inferred_type"] == "string"
    assert cat["distinct_count"] == 2
    assert cat["duplicate_percentage"] == 50.0
    assert cat["numeric_stats"] is None
    assert cat["top_values"][0] == {"value": "A", "count": 3}

    # Datetime
    dt = cols["created_at"]
    assert dt["inferred_type"] == "datetime"
    assert dt["numeric_stats"] == {"min_date": "2026-12-01", "max_date": "2026-12-04"}

    # NULL-heavy (3/4 = 75%)
    nh = cols["null_heavy"]
    assert nh["null_count"] == 3
    assert nh["null_percentage"] == 75.0

    # Mixed-type falls back to string with no numeric stats
    mx = cols["mixed"]
    assert mx["inferred_type"] == "string"
    assert mx["numeric_stats"] is None


def test_profile_large_csv_streaming_and_reservoir(tmp_path: Path):
    p = tmp_path / "large.csv"
    with p.open("w", encoding="utf-8") as fh:
        fh.write("id,val\n")
        for i in range(1, 25_001):
            fh.write(f"{i},{i % 100}\n")

    res = profile_csv_file(str(p))
    assert res["row_count"] == 25_000
    cols = {c["column_name"]: c for c in res["columns"]}
    assert cols["id"]["numeric_stats"]["min"] == 1.0
    assert cols["id"]["numeric_stats"]["max"] == 25000.0
    assert cols["val"]["distinct_count"] == 100


def test_pg_profiler_uses_tablesample_for_large_tables_and_handles_unsupported(monkeypatch):
    executed: list[str] = []
    responses = iter(
        [
            (2_000_000,),  # COUNT(*) > 1M triggers TABLESAMPLE
            (1024000,),  # pg_total_relation_size
            (0, 500),  # amount null/distinct
            (1.0, 999.0, 100.5, 25.0, [50.0, 100.0, 150.0]),  # amount stats
            (100, 3),  # status null/distinct
            [("PAID", 1500), ("PENDING", 400)],  # status top values
            (10, 50),  # payload (jsonb unsupported) null/distinct
        ]
    )

    mock_cursor = MagicMock()
    mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
    mock_cursor.__exit__ = MagicMock(return_value=False)

    def _exec(sql, params=None):
        executed.append(sql)

    mock_cursor.execute.side_effect = _exec
    mock_cursor.fetchone.side_effect = lambda: next(responses)
    mock_cursor.fetchall.side_effect = lambda: next(responses)

    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor
    monkeypatch.setattr(psycopg, "connect", lambda **kwargs: mock_conn)

    res = profile_postgres_table(
        {"host": "db.test", "port": 5432, "database": "db", "username": "u"},
        "p",
        "public",
        "orders",
        [
            {"name": "amount", "data_type": "numeric"},
            {"name": "status", "data_type": "text"},
            {"name": "payload", "data_type": "jsonb"},
        ],
    )

    assert res["row_count"] == 2_000_000
    assert any("TABLESAMPLE SYSTEM (10)" in sql for sql in executed)
    cols = {c["column_name"]: c for c in res["columns"]}
    assert cols["amount"]["numeric_stats"]["median"] == 100.0
    assert cols["status"]["top_values"][0]["value"] == "PAID"
    assert cols["payload"]["inferred_type"] == "unsupported"
    assert cols["payload"]["numeric_stats"] is None
    assert cols["payload"]["top_values"] is None
