import csv
import re
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.modules.rules.models import RuleCheckStatus

_NULL_TOKENS = {"", "null", "none", "na", "n/a", "nan"}


@dataclass
class EvaluationOutcome:
    status: RuleCheckStatus
    measured_value: str | None
    expected_value: str | None
    details: dict[str, Any] | None = None
    error_message: str | None = None


@dataclass
class RuleEvaluationContext:
    row_count: int
    columns: dict[str, dict[str, Any]]
    schema_columns: list[str]
    last_updated_at: datetime | None = None
    previous_row_count: int | None = None
    has_breaking_schema_drift: bool = False
    csv_file_path: str | None = None


class RuleEvaluator(ABC):
    """Base class for deterministic data quality rule evaluators."""

    rule_type: str = ""

    @abstractmethod
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        """Raise ValueError if rule configuration is invalid."""

    @abstractmethod
    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        """Deterministically evaluate the rule against the dataset context."""


RULE_REGISTRY: dict[str, type[RuleEvaluator]] = {}


def register_rule(rule_type: str) -> Callable[[type[RuleEvaluator]], type[RuleEvaluator]]:
    def _decorator(cls: type[RuleEvaluator]) -> type[RuleEvaluator]:
        cls.rule_type = rule_type
        RULE_REGISTRY[rule_type] = cls
        return cls

    return _decorator


def get_evaluator(rule_type: str) -> RuleEvaluator:
    cls = RULE_REGISTRY.get(rule_type)
    if not cls:
        raise ValueError(f"Unsupported rule_type: {rule_type}")
    return cls()


def _require_column(column_name: str | None, ctx: RuleEvaluationContext) -> dict[str, Any] | None:
    if not column_name:
        return None
    return ctx.columns.get(column_name)


def _iter_csv_column(csv_file_path: str | None, column_name: str) -> list[str] | None:
    if not csv_file_path:
        return None
    path = Path(csv_file_path)
    if not path.exists():
        return None
    values: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        try:
            headers = [h.strip() for h in next(reader)]
        except StopIteration:
            return []
        if column_name not in headers:
            return None
        idx = headers.index(column_name)
        for row in reader:
            val = row[idx].strip() if idx < len(row) else ""
            if val.lower() not in _NULL_TOKENS:
                values.append(val)
    return values


# ---------------- 1. COMPLETENESS ----------------


@register_rule("null_count_max")
class NullCountMaxEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for null_count_max")
        max_nulls = config.get("max_null_count")
        if not isinstance(max_nulls, (int, float)) or max_nulls < 0:
            raise ValueError("config.max_null_count must be a non-negative number")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        threshold = int(config["max_null_count"])
        measured = int(col["null_count"])
        passed = measured <= threshold
        return EvaluationOutcome(
            RuleCheckStatus.PASS if passed else RuleCheckStatus.FAIL,
            str(measured),
            f"<= {threshold}",
        )


@register_rule("null_pct_max")
class NullPctMaxEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for null_pct_max")
        max_pct = config.get("max_null_pct")
        if not isinstance(max_pct, (int, float)) or not (0 <= max_pct <= 100):
            raise ValueError("config.max_null_pct must be between 0 and 100")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        threshold = float(config["max_null_pct"])
        measured = float(col["null_percentage"])
        passed = measured <= threshold
        return EvaluationOutcome(
            RuleCheckStatus.PASS if passed else RuleCheckStatus.FAIL,
            f"{measured}%",
            f"<= {threshold}%",
        )


@register_rule("required_columns")
class RequiredColumnsEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        cols = config.get("columns")
        if not isinstance(cols, list) or not cols or not all(isinstance(c, str) for c in cols):
            raise ValueError("config.columns must be a non-empty list of column names")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        required = set(config["columns"])
        present = set(ctx.schema_columns or ctx.columns.keys())
        missing = sorted(required - present)
        return EvaluationOutcome(
            RuleCheckStatus.PASS if not missing else RuleCheckStatus.FAIL,
            f"missing={len(missing)}",
            "missing=0",
            details={"missing_columns": missing},
        )


# ---------------- 2. UNIQUENESS ----------------


@register_rule("unique_column")
class UniqueColumnEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for unique_column")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        dup_pct = float(col.get("duplicate_percentage", 0.0))
        passed = dup_pct == 0.0
        return EvaluationOutcome(
            RuleCheckStatus.PASS if passed else RuleCheckStatus.FAIL,
            f"{dup_pct}% duplicates",
            "0.0% duplicates",
        )


@register_rule("duplicate_row_max")
class DuplicateRowMaxEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for duplicate_row_max")
        max_dup = config.get("max_duplicate_pct")
        if not isinstance(max_dup, (int, float)) or not (0 <= max_dup <= 100):
            raise ValueError("config.max_duplicate_pct must be between 0 and 100")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        threshold = float(config["max_duplicate_pct"])
        measured = float(col.get("duplicate_percentage", 0.0))
        return EvaluationOutcome(
            RuleCheckStatus.PASS if measured <= threshold else RuleCheckStatus.FAIL,
            f"{measured}%",
            f"<= {threshold}%",
        )


# ---------------- 3. VALIDITY ----------------


@register_rule("numeric_range")
class NumericRangeEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for numeric_range")
        mn = config.get("min")
        mx = config.get("max")
        if mn is None and mx is None:
            raise ValueError("config.min or config.max must be provided")
        if mn is not None and mx is not None and float(mn) > float(mx):
            raise ValueError("config.min cannot exceed config.max")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        if ctx.row_count == 0:
            return EvaluationOutcome(RuleCheckStatus.PASS, "0 rows", "in range")

        stats = col.get("numeric_stats")
        if not stats or "min" not in stats or "max" not in stats:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR,
                None,
                None,
                error_message=f"Column '{column_name}' is not numeric.",
            )
        mn_bound = config.get("min")
        mx_bound = config.get("max")
        obs_min = float(stats["min"])
        obs_max = float(stats["max"])
        ok_min = True if mn_bound is None else obs_min >= float(mn_bound)
        ok_max = True if mx_bound is None else obs_max <= float(mx_bound)
        return EvaluationOutcome(
            RuleCheckStatus.PASS if (ok_min and ok_max) else RuleCheckStatus.FAIL,
            f"[{obs_min}, {obs_max}]",
            f"[{mn_bound}, {mx_bound}]",
        )


@register_rule("accepted_values")
class AcceptedValuesEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for accepted_values")
        vals = config.get("values")
        if not isinstance(vals, list) or not vals:
            raise ValueError("config.values must be a non-empty list")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        if ctx.row_count == 0:
            return EvaluationOutcome(RuleCheckStatus.PASS, "0 violations", "0 violations")

        allowed = {str(v) for v in config["values"]}
        raw_vals = _iter_csv_column(ctx.csv_file_path, column_name or "")
        if raw_vals is not None:
            invalid = [v for v in raw_vals if v not in allowed]
            return EvaluationOutcome(
                RuleCheckStatus.PASS if not invalid else RuleCheckStatus.FAIL,
                f"{len(invalid)} invalid",
                "0 invalid",
                details={"sample_invalid": invalid[:5]},
            )

        top_vals = col.get("top_values") or []
        invalid_top = [tv["value"] for tv in top_vals if str(tv["value"]) not in allowed]
        return EvaluationOutcome(
            RuleCheckStatus.PASS if not invalid_top else RuleCheckStatus.FAIL,
            f"{len(invalid_top)} unexpected top values",
            "0 unexpected",
            details={"sample_invalid": invalid_top[:5]},
        )


@register_rule("regex_match")
class RegexMatchEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for regex_match")
        pattern = config.get("pattern")
        if not isinstance(pattern, str) or not pattern or len(pattern) > 256:
            raise ValueError("config.pattern must be a non-empty regex string (<= 256 chars)")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Invalid regex pattern: {exc}") from exc

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        if ctx.row_count == 0:
            return EvaluationOutcome(RuleCheckStatus.PASS, "0 mismatches", "0 mismatches")

        regex = re.compile(config["pattern"])
        raw_vals = _iter_csv_column(ctx.csv_file_path, column_name or "")
        if raw_vals is not None:
            mismatches = [v for v in raw_vals if not regex.match(v)]
            return EvaluationOutcome(
                RuleCheckStatus.PASS if not mismatches else RuleCheckStatus.FAIL,
                f"{len(mismatches)} mismatches",
                "0 mismatches",
            )
        top_vals = col.get("top_values") or []
        mismatches = [tv["value"] for tv in top_vals if not regex.match(str(tv["value"]))]
        return EvaluationOutcome(
            RuleCheckStatus.PASS if not mismatches else RuleCheckStatus.FAIL,
            f"{len(mismatches)} mismatches",
            "0 mismatches",
        )


@register_rule("date_range")
class DateRangeEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        if not column_name:
            raise ValueError("column_name is required for date_range")
        if not config.get("min_date") and not config.get("max_date"):
            raise ValueError("config.min_date or config.max_date must be provided")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        col = _require_column(column_name, ctx)
        if col is None:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR, None, None, error_message=f"Column '{column_name}' not found."
            )
        if ctx.row_count == 0:
            return EvaluationOutcome(RuleCheckStatus.PASS, "0 rows", "in range")

        stats = col.get("numeric_stats")
        if not stats or "min_date" not in stats:
            return EvaluationOutcome(
                RuleCheckStatus.ERROR,
                None,
                None,
                error_message=f"Column '{column_name}' is not a datetime column.",
            )
        obs_min = str(stats["min_date"])
        obs_max = str(stats["max_date"])
        mn_bound = config.get("min_date")
        mx_bound = config.get("max_date")
        ok_min = True if not mn_bound else obs_min >= str(mn_bound)
        ok_max = True if not mx_bound else obs_max <= str(mx_bound)
        return EvaluationOutcome(
            RuleCheckStatus.PASS if (ok_min and ok_max) else RuleCheckStatus.FAIL,
            f"[{obs_min}, {obs_max}]",
            f"[{mn_bound}, {mx_bound}]",
        )


# ---------------- 4. FRESHNESS ----------------


@register_rule("max_age_minutes")
class MaxAgeMinutesEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        max_age = config.get("max_age_minutes")
        if not isinstance(max_age, (int, float)) or max_age <= 0:
            raise ValueError("config.max_age_minutes must be a positive number")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        if not ctx.last_updated_at:
            return EvaluationOutcome(
                RuleCheckStatus.FAIL, "unknown", f"<= {config['max_age_minutes']}m"
            )
        now = datetime.now(UTC)
        last = ctx.last_updated_at
        if last.tzinfo is None:
            last = last.replace(tzinfo=UTC)
        age_minutes = round((now - last).total_seconds() / 60.0, 2)
        threshold = float(config["max_age_minutes"])
        return EvaluationOutcome(
            RuleCheckStatus.PASS if age_minutes <= threshold else RuleCheckStatus.FAIL,
            f"{age_minutes}m",
            f"<= {threshold}m",
        )


# ---------------- 5. VOLUME ----------------


@register_rule("row_count_min")
class RowCountMinEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        mn = config.get("min_rows")
        if not isinstance(mn, int) or mn < 0:
            raise ValueError("config.min_rows must be a non-negative integer")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        threshold = int(config["min_rows"])
        return EvaluationOutcome(
            RuleCheckStatus.PASS if ctx.row_count >= threshold else RuleCheckStatus.FAIL,
            str(ctx.row_count),
            f">= {threshold}",
        )


@register_rule("row_count_max")
class RowCountMaxEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        mx = config.get("max_rows")
        if not isinstance(mx, int) or mx < 0:
            raise ValueError("config.max_rows must be a non-negative integer")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        threshold = int(config["max_rows"])
        return EvaluationOutcome(
            RuleCheckStatus.PASS if ctx.row_count <= threshold else RuleCheckStatus.FAIL,
            str(ctx.row_count),
            f"<= {threshold}",
        )


@register_rule("row_count_pct_change")
class RowCountPctChangeEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        pct = config.get("max_pct_change")
        if not isinstance(pct, (int, float)) or pct <= 0:
            raise ValueError("config.max_pct_change must be a positive number")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        if ctx.previous_row_count is None or ctx.previous_row_count == 0:
            return EvaluationOutcome(
                RuleCheckStatus.PASS, "no prior baseline", f"<= {config['max_pct_change']}%"
            )
        pct_change = round(
            (abs(ctx.row_count - ctx.previous_row_count) / ctx.previous_row_count) * 100.0, 2
        )
        threshold = float(config["max_pct_change"])
        return EvaluationOutcome(
            RuleCheckStatus.PASS if pct_change <= threshold else RuleCheckStatus.FAIL,
            f"{pct_change}%",
            f"<= {threshold}%",
        )


# ---------------- 6. SCHEMA CONSISTENCY ----------------


@register_rule("expected_columns")
class ExpectedColumnsEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        cols = config.get("columns")
        if not isinstance(cols, list) or not cols:
            raise ValueError("config.columns must be a non-empty list")

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        expected = set(config["columns"])
        actual = set(ctx.schema_columns or ctx.columns.keys())
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        passed = not missing and not extra
        return EvaluationOutcome(
            RuleCheckStatus.PASS if passed else RuleCheckStatus.FAIL,
            f"missing={len(missing)}, extra={len(extra)}",
            "exact match",
            details={"missing": missing, "extra": extra},
        )


@register_rule("schema_drift_forbidden")
class SchemaDriftForbiddenEvaluator(RuleEvaluator):
    def validate_config(self, column_name: str | None, config: dict[str, Any]) -> None:
        return None

    def evaluate(
        self, column_name: str | None, config: dict[str, Any], ctx: RuleEvaluationContext
    ) -> EvaluationOutcome:
        return EvaluationOutcome(
            RuleCheckStatus.FAIL if ctx.has_breaking_schema_drift else RuleCheckStatus.PASS,
            "breaking_drift" if ctx.has_breaking_schema_drift else "no_breaking_drift",
            "no_breaking_drift",
        )
