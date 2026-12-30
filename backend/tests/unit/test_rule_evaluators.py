from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.modules.rules.evaluators import RuleEvaluationContext, get_evaluator
from app.modules.rules.models import RuleCheckStatus


def _sample_ctx(csv_path: str | None = None) -> RuleEvaluationContext:
    return RuleEvaluationContext(
        row_count=100,
        columns={
            "id": {
                "inferred_type": "integer",
                "null_count": 0,
                "null_percentage": 0.0,
                "distinct_count": 100,
                "duplicate_percentage": 0.0,
                "numeric_stats": {"min": 1.0, "max": 100.0, "mean": 50.5},
                "top_values": None,
            },
            "amount": {
                "inferred_type": "float",
                "null_count": 5,
                "null_percentage": 5.0,
                "distinct_count": 80,
                "duplicate_percentage": 15.79,
                "numeric_stats": {"min": 0.0, "max": 500.0, "mean": 120.0},
                "top_values": None,
            },
            "status": {
                "inferred_type": "string",
                "null_count": 0,
                "null_percentage": 0.0,
                "distinct_count": 2,
                "duplicate_percentage": 98.0,
                "numeric_stats": None,
                "top_values": [{"value": "PAID", "count": 70}, {"value": "PENDING", "count": 30}],
            },
            "created_at": {
                "inferred_type": "datetime",
                "null_count": 0,
                "null_percentage": 0.0,
                "distinct_count": 10,
                "duplicate_percentage": 90.0,
                "numeric_stats": {"min_date": "2026-12-01", "max_date": "2026-12-28"},
                "top_values": None,
            },
        },
        schema_columns=["id", "amount", "status", "created_at"],
        last_updated_at=datetime.now(UTC) - timedelta(minutes=30),
        previous_row_count=80,
        has_breaking_schema_drift=False,
        csv_file_path=csv_path,
    )


def test_completeness_rules_pass_fail_boundary_and_missing():
    ctx = _sample_ctx()
    # Boundary pass: null_count == 5 <= 5
    res = get_evaluator("null_count_max").evaluate("amount", {"max_null_count": 5}, ctx)
    assert res.status == RuleCheckStatus.PASS

    # Fail: null_pct 5.0 > 2.0
    res = get_evaluator("null_pct_max").evaluate("amount", {"max_null_pct": 2.0}, ctx)
    assert res.status == RuleCheckStatus.FAIL

    # Missing column -> ERROR
    res = get_evaluator("null_pct_max").evaluate("nonexistent", {"max_null_pct": 5.0}, ctx)
    assert res.status == RuleCheckStatus.ERROR

    # Required columns
    assert (
        get_evaluator("required_columns").evaluate(None, {"columns": ["id", "amount"]}, ctx).status
        == RuleCheckStatus.PASS
    )
    assert (
        get_evaluator("required_columns").evaluate(None, {"columns": ["id", "missing_col"]}, ctx).status
        == RuleCheckStatus.FAIL
    )


def test_uniqueness_rules():
    ctx = _sample_ctx()
    assert get_evaluator("unique_column").evaluate("id", {}, ctx).status == RuleCheckStatus.PASS
    assert get_evaluator("unique_column").evaluate("amount", {}, ctx).status == RuleCheckStatus.FAIL
    assert (
        get_evaluator("duplicate_row_max").evaluate("amount", {"max_duplicate_pct": 20.0}, ctx).status
        == RuleCheckStatus.PASS
    )


def test_validity_rules_and_unexpected_types(tmp_path: Path):
    csv_file = tmp_path / "valid.csv"
    csv_file.write_text("status,email\nPAID,a@b.com\nPENDING,c@d.org\n", encoding="utf-8")
    ctx = _sample_ctx(str(csv_file))

    # Numeric range pass & fail & wrong type
    assert (
        get_evaluator("numeric_range").evaluate("amount", {"min": 0, "max": 500}, ctx).status
        == RuleCheckStatus.PASS
    )
    assert (
        get_evaluator("numeric_range").evaluate("amount", {"min": 0, "max": 400}, ctx).status
        == RuleCheckStatus.FAIL
    )
    assert (
        get_evaluator("numeric_range").evaluate("status", {"min": 0, "max": 10}, ctx).status
        == RuleCheckStatus.ERROR
    )

    # Accepted values & regex
    assert (
        get_evaluator("accepted_values")
        .evaluate("status", {"values": ["PAID", "PENDING"]}, ctx)
        .status
        == RuleCheckStatus.PASS
    )
    assert (
        get_evaluator("accepted_values").evaluate("status", {"values": ["PAID"]}, ctx).status
        == RuleCheckStatus.FAIL
    )
    assert (
        get_evaluator("regex_match")
        .evaluate("status", {"pattern": "^[A-Z]+$"}, ctx)
        .status
        == RuleCheckStatus.PASS
    )

    # Date range
    assert (
        get_evaluator("date_range")
        .evaluate("created_at", {"min_date": "2026-12-01", "max_date": "2026-12-31"}, ctx)
        .status
        == RuleCheckStatus.PASS
    )
    assert (
        get_evaluator("date_range")
        .evaluate("created_at", {"max_date": "2026-12-15"}, ctx)
        .status
        == RuleCheckStatus.FAIL
    )


def test_freshness_volume_schema_and_empty_dataset():
    ctx = _sample_ctx()
    assert (
        get_evaluator("max_age_minutes").evaluate(None, {"max_age_minutes": 60}, ctx).status
        == RuleCheckStatus.PASS
    )
    assert (
        get_evaluator("max_age_minutes").evaluate(None, {"max_age_minutes": 10}, ctx).status
        == RuleCheckStatus.FAIL
    )

    assert get_evaluator("row_count_min").evaluate(None, {"min_rows": 100}, ctx).status == RuleCheckStatus.PASS
    assert get_evaluator("row_count_max").evaluate(None, {"max_rows": 99}, ctx).status == RuleCheckStatus.FAIL
    # 100 vs 80 = +25%
    assert (
        get_evaluator("row_count_pct_change").evaluate(None, {"max_pct_change": 25.0}, ctx).status
        == RuleCheckStatus.PASS
    )
    assert (
        get_evaluator("row_count_pct_change").evaluate(None, {"max_pct_change": 20.0}, ctx).status
        == RuleCheckStatus.FAIL
    )

    assert (
        get_evaluator("expected_columns")
        .evaluate(None, {"columns": ["id", "amount", "status", "created_at"]}, ctx)
        .status
        == RuleCheckStatus.PASS
    )
    assert (
        get_evaluator("schema_drift_forbidden").evaluate(None, {}, ctx).status
        == RuleCheckStatus.PASS
    )
    ctx.has_breaking_schema_drift = True
    assert (
        get_evaluator("schema_drift_forbidden").evaluate(None, {}, ctx).status
        == RuleCheckStatus.FAIL
    )

    # Empty dataset
    empty_ctx = RuleEvaluationContext(row_count=0, columns={}, schema_columns=[])
    assert get_evaluator("row_count_min").evaluate(None, {"min_rows": 1}, empty_ctx).status == RuleCheckStatus.FAIL


def test_invalid_configurations_raise_value_error():
    with pytest.raises(ValueError):
        get_evaluator("unknown_rule")
    with pytest.raises(ValueError):
        get_evaluator("null_pct_max").validate_config("col", {"max_null_pct": 150})
    with pytest.raises(ValueError):
        get_evaluator("numeric_range").validate_config("col", {"min": 100, "max": 10})
    with pytest.raises(ValueError):
        get_evaluator("regex_match").validate_config("col", {"pattern": "[invalid"})
