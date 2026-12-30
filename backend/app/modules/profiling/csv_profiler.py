import csv
import math
import random
from collections import Counter
from pathlib import Path
from typing import Any

from app.modules.sources.csv_handler import _infer_scalar_type, _merge_column_types

_RESERVOIR_LIMIT = 10_000
_DISTINCT_CAP = 100_000


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def profile_csv_file(file_path: str) -> dict[str, Any]:
    """Stream-profile a CSV file with bounded memory using Welford + reservoir sampling."""
    path = Path(file_path)
    size_bytes = path.stat().st_size
    rng = random.Random(42)

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        try:
            headers = [h.strip() for h in next(reader)]
        except StopIteration:
            return {"row_count": 0, "column_count": 0, "size_bytes": size_bytes, "columns": []}

        n_cols = len(headers)
        row_count = 0
        null_counts = [0] * n_cols
        type_sets: list[set[str]] = [set() for _ in range(n_cols)]
        counters: list[Counter[str]] = [Counter() for _ in range(n_cols)]

        # Welford + reservoir state per column
        num_n = [0] * n_cols
        num_mean = [0.0] * n_cols
        num_m2 = [0.0] * n_cols
        num_min: list[float | None] = [None] * n_cols
        num_max: list[float | None] = [None] * n_cols
        reservoirs: list[list[float]] = [[] for _ in range(n_cols)]
        date_min: list[str | None] = [None] * n_cols
        date_max: list[str | None] = [None] * n_cols

        for row in reader:
            row_count += 1
            for i in range(n_cols):
                raw = row[i].strip() if i < len(row) else ""
                scalar = _infer_scalar_type(raw)
                type_sets[i].add(scalar)
                if scalar == "null":
                    null_counts[i] += 1
                    continue

                if len(counters[i]) < _DISTINCT_CAP or raw in counters[i]:
                    counters[i][raw] += 1

                if scalar in {"integer", "float"}:
                    val = float(raw)
                    num_n[i] += 1
                    delta = val - num_mean[i]
                    num_mean[i] += delta / num_n[i]
                    num_m2[i] += delta * (val - num_mean[i])
                    num_min[i] = val if num_min[i] is None else min(num_min[i], val)  # type: ignore[type-var]
                    num_max[i] = val if num_max[i] is None else max(num_max[i], val)  # type: ignore[type-var]

                    if len(reservoirs[i]) < _RESERVOIR_LIMIT:
                        reservoirs[i].append(val)
                    else:
                        j = rng.randint(0, num_n[i] - 1)
                        if j < _RESERVOIR_LIMIT:
                            reservoirs[i][j] = val
                elif scalar == "datetime":
                    date_min[i] = raw if date_min[i] is None else min(date_min[i], raw)  # type: ignore[type-var]
                    date_max[i] = raw if date_max[i] is None else max(date_max[i], raw)  # type: ignore[type-var]

    columns_out: list[dict[str, Any]] = []
    for i, col_name in enumerate(headers):
        inferred = _merge_column_types(type_sets[i])
        null_cnt = null_counts[i]
        non_null = row_count - null_cnt
        null_pct = round((null_cnt / row_count) * 100, 2) if row_count > 0 else 0.0
        distinct_cnt = len(counters[i])
        dup_pct = (
            round(((non_null - distinct_cnt) / non_null) * 100, 2)
            if non_null > 0 and distinct_cnt <= non_null
            else 0.0
        )

        numeric_stats: dict[str, Any] | None = None
        top_values: list[dict[str, Any]] | None = None

        if inferred in {"integer", "float"} and num_n[i] > 0:
            sorted_sample = sorted(reservoirs[i])
            std = math.sqrt(num_m2[i] / (num_n[i] - 1)) if num_n[i] > 1 else 0.0
            numeric_stats = {
                "min": round(num_min[i], 4) if num_min[i] is not None else None,
                "max": round(num_max[i], 4) if num_max[i] is not None else None,
                "mean": round(num_mean[i], 4),
                "std": round(std, 4),
                "q25": round(_percentile(sorted_sample, 0.25), 4),
                "median": round(_percentile(sorted_sample, 0.50), 4),
                "q75": round(_percentile(sorted_sample, 0.75), 4),
            }
        elif inferred == "datetime":
            numeric_stats = {
                "min_date": date_min[i],
                "max_date": date_max[i],
            }
        elif inferred in {"string", "boolean"}:
            top_values = [
                {"value": val, "count": cnt}
                for val, cnt in counters[i].most_common(10)
            ]

        columns_out.append(
            {
                "column_name": col_name,
                "inferred_type": inferred,
                "native_type": f"csv:{inferred}",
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
        "column_count": n_cols,
        "size_bytes": size_bytes,
        "columns": columns_out,
    }
