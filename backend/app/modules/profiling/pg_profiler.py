from typing import Any

from app.modules.sources.postgres_connector import open_readonly_pg_connection
from app.modules.sources.security import quote_pg_identifier

_PG_NUMERIC_TYPES = {
    "smallint",
    "integer",
    "bigint",
    "decimal",
    "numeric",
    "real",
    "double precision",
    "int2",
    "int4",
    "int8",
    "float4",
    "float8",
}
_PG_DATE_TYPES = {"date", "timestamp without time zone", "timestamp with time zone", "timestamp"}
_PG_TEXT_TYPES = {"character varying", "varchar", "character", "char", "text", "boolean"}


def _classify_pg_type(native_type: str) -> str:
    lower = native_type.lower()
    if lower in _PG_NUMERIC_TYPES:
        return "numeric"
    if lower in _PG_DATE_TYPES:
        return "datetime"
    if lower in _PG_TEXT_TYPES:
        return "categorical"
    return "unsupported"


def profile_postgres_table(
    config: dict[str, Any],
    password: str,
    schema_name: str,
    table_name: str,
    columns: list[dict[str, Any]],
) -> dict[str, Any]:
    """Profile a PostgreSQL table using read-only SQL pushdown aggregations."""
    q_schema = quote_pg_identifier(schema_name)
    q_table = quote_pg_identifier(table_name)
    fq_table = f"{q_schema}.{q_table}"

    with open_readonly_pg_connection(config, password) as conn, conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {fq_table}")
        row_count = int(cur.fetchone()[0])

        cur.execute("SELECT pg_total_relation_size(%s)", (f"{schema_name}.{table_name}",))
        size_row = cur.fetchone()
        size_bytes = int(size_row[0]) if size_row and size_row[0] is not None else None

        sample_clause = " TABLESAMPLE SYSTEM (10)" if row_count > 1_000_000 else ""
        columns_out: list[dict[str, Any]] = []

        for col in columns:
            col_name = col["name"]
            native_type = col.get("data_type", "unknown")
            inferred = _classify_pg_type(native_type)
            q_col = quote_pg_identifier(col_name)

            if row_count == 0:
                columns_out.append(
                    {
                        "column_name": col_name,
                        "inferred_type": inferred,
                        "native_type": native_type,
                        "null_count": 0,
                        "null_percentage": 0.0,
                        "distinct_count": 0,
                        "duplicate_percentage": 0.0,
                        "numeric_stats": None,
                        "top_values": None,
                    }
                )
                continue

            cur.execute(
                f"SELECT COUNT(*) - COUNT({q_col}), COUNT(DISTINCT {q_col}) "
                f"FROM {fq_table}{sample_clause}"
            )
            null_cnt, distinct_cnt = cur.fetchone()
            null_cnt = int(null_cnt or 0)
            distinct_cnt = int(distinct_cnt or 0)
            non_null = max(row_count - null_cnt, 0)
            null_pct = round((null_cnt / row_count) * 100, 2) if row_count > 0 else 0.0
            dup_pct = (
                round(((non_null - distinct_cnt) / non_null) * 100, 2)
                if non_null > 0 and distinct_cnt <= non_null
                else 0.0
            )

            numeric_stats: dict[str, Any] | None = None
            top_values: list[dict[str, Any]] | None = None

            if inferred == "numeric" and non_null > 0:
                cur.execute(
                    f"SELECT MIN({q_col}), MAX({q_col}), AVG({q_col}), STDDEV_SAMP({q_col}), "
                    f"PERCENTILE_CONT(ARRAY[0.25, 0.5, 0.75]) WITHIN GROUP (ORDER BY {q_col}) "
                    f"FROM {fq_table}{sample_clause}"
                )
                mn, mx, avg, std, pcts = cur.fetchone()
                if mn is not None:
                    numeric_stats = {
                        "min": round(float(mn), 4),
                        "max": round(float(mx), 4),
                        "mean": round(float(avg), 4),
                        "std": round(float(std or 0.0), 4),
                        "q25": round(float(pcts[0]), 4) if pcts else None,
                        "median": round(float(pcts[1]), 4) if pcts else None,
                        "q75": round(float(pcts[2]), 4) if pcts else None,
                    }
            elif inferred == "datetime" and non_null > 0:
                cur.execute(f"SELECT MIN({q_col}), MAX({q_col}) FROM {fq_table}{sample_clause}")
                mn, mx = cur.fetchone()
                numeric_stats = {
                    "min_date": str(mn) if mn is not None else None,
                    "max_date": str(mx) if mx is not None else None,
                }
            elif inferred == "categorical" and non_null > 0:
                cur.execute(
                    f"SELECT {q_col}::text, COUNT(*) AS cnt FROM {fq_table}{sample_clause} "
                    f"WHERE {q_col} IS NOT NULL GROUP BY {q_col} ORDER BY cnt DESC LIMIT 10"
                )
                top_values = [{"value": r[0], "count": int(r[1])} for r in cur.fetchall()]

            columns_out.append(
                {
                    "column_name": col_name,
                    "inferred_type": inferred,
                    "native_type": native_type,
                    "null_count": null_cnt,
                    "null_percentage": null_pct,
                    "distinct_count": distinct_cnt,
                    "duplicate_percentage": dup_pct,
                    "numeric_stats": numeric_stats,
                    "top_values": top_values,
                }
            )

    return {
        "row_count": row_count,
        "column_count": len(columns),
        "size_bytes": size_bytes,
        "columns": columns_out,
    }
