from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.datasets.models import SchemaVersion
from app.modules.datasets.service import get_org_dataset
from app.modules.profiling.models import ProfilingRun, ProfilingStatus
from app.modules.profiling.service import run_dataset_profiling
from app.modules.rules.evaluators import RuleEvaluationContext, get_evaluator
from app.modules.rules.models import QualityCheckRun, QualityRule, RuleCheckStatus
from app.modules.rules.schemas import QualityRuleCreate, QualityRuleUpdate


def create_quality_rule(db: Session, org_id: UUID, payload: QualityRuleCreate) -> QualityRule:
    get_org_dataset(db, org_id, payload.dataset_id)
    try:
        evaluator = get_evaluator(payload.rule_type)
        evaluator.validate_config(payload.column_name, payload.config)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    rule = QualityRule(
        organization_id=org_id,
        dataset_id=payload.dataset_id,
        name=payload.name.strip(),
        description=payload.description,
        column_name=payload.column_name,
        rule_type=payload.rule_type,
        config=payload.config,
        severity=payload.severity.value,
        is_enabled=payload.is_enabled,
        frequency_minutes=payload.frequency_minutes,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def get_org_rule(db: Session, org_id: UUID, rule_id: UUID) -> QualityRule:
    rule = db.scalar(
        select(QualityRule).where(
            QualityRule.id == rule_id,
            QualityRule.organization_id == org_id,
        )
    )
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality rule not found.")
    return rule


def list_org_rules(
    db: Session,
    org_id: UUID,
    dataset_id: UUID | None = None,
    is_enabled: bool | None = None,
) -> list[QualityRule]:
    stmt = select(QualityRule).where(QualityRule.organization_id == org_id)
    if dataset_id is not None:
        stmt = stmt.where(QualityRule.dataset_id == dataset_id)
    if is_enabled is not None:
        stmt = stmt.where(QualityRule.is_enabled == is_enabled)
    return list(db.scalars(stmt.order_by(QualityRule.created_at.desc())).all())


def update_org_rule(
    db: Session, org_id: UUID, rule_id: UUID, payload: QualityRuleUpdate
) -> QualityRule:
    rule = get_org_rule(db, org_id, rule_id)
    new_config = payload.config if payload.config is not None else rule.config
    try:
        evaluator = get_evaluator(rule.rule_type)
        evaluator.validate_config(rule.column_name, new_config)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if payload.name is not None:
        rule.name = payload.name.strip()
    if payload.description is not None:
        rule.description = payload.description
    if payload.config is not None:
        rule.config = payload.config
    if payload.severity is not None:
        rule.severity = payload.severity.value
    if payload.is_enabled is not None:
        rule.is_enabled = payload.is_enabled
    if payload.frequency_minutes is not None:
        rule.frequency_minutes = payload.frequency_minutes

    db.commit()
    db.refresh(rule)
    return rule


def delete_org_rule(db: Session, org_id: UUID, rule_id: UUID) -> None:
    rule = get_org_rule(db, org_id, rule_id)
    db.delete(rule)
    db.commit()


def build_evaluation_context(
    db: Session, org_id: UUID, dataset_id: UUID, latest_run: ProfilingRun | None = None
) -> RuleEvaluationContext:
    dataset = get_org_dataset(db, org_id, dataset_id)
    runs = list(
        db.scalars(
            select(ProfilingRun)
            .options(selectinload(ProfilingRun.column_profiles))
            .where(
                ProfilingRun.dataset_id == dataset_id,
                ProfilingRun.organization_id == org_id,
                ProfilingRun.status == ProfilingStatus.COMPLETED.value,
            )
            .order_by(ProfilingRun.started_at.desc())
            .limit(2)
        ).all()
    )

    if latest_run is None:
        if not runs:
            latest_run = run_dataset_profiling(db, org_id, dataset_id)
            prev_row_count = None
        else:
            latest_run = runs[0]
            prev_row_count = runs[1].row_count if len(runs) > 1 else None
    else:
        prev_row_count = runs[1].row_count if len(runs) > 1 else None

    latest_schema = db.scalar(
        select(SchemaVersion)
        .where(
            SchemaVersion.dataset_id == dataset_id,
            SchemaVersion.organization_id == org_id,
        )
        .order_by(SchemaVersion.version_number.desc())
    )
    schema_cols = (
        [c["name"] for c in latest_schema.columns_snapshot] if latest_schema else []
    )
    cols_map = {
        cp.column_name: {
            "inferred_type": cp.inferred_type,
            "null_count": cp.null_count,
            "null_percentage": cp.null_percentage,
            "distinct_count": cp.distinct_count,
            "duplicate_percentage": cp.duplicate_percentage,
            "numeric_stats": cp.numeric_stats,
            "top_values": cp.top_values,
        }
        for cp in latest_run.column_profiles
    }

    return RuleEvaluationContext(
        row_count=latest_run.row_count,
        columns=cols_map,
        schema_columns=schema_cols,
        last_updated_at=dataset.last_profiled_at or latest_run.completed_at,
        previous_row_count=prev_row_count,
        has_breaking_schema_drift=bool(latest_schema and latest_schema.has_breaking_change),
        csv_file_path=dataset.file_path,
    )


def execute_quality_rule(
    db: Session, org_id: UUID, rule_id: UUID, ctx: RuleEvaluationContext | None = None
) -> QualityCheckRun:
    rule = get_org_rule(db, org_id, rule_id)
    if not rule.is_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot execute a disabled quality rule.",
        )

    eval_ctx = ctx or build_evaluation_context(db, org_id, rule.dataset_id)
    try:
        evaluator = get_evaluator(rule.rule_type)
        outcome = evaluator.evaluate(rule.column_name, rule.config, eval_ctx)
    except Exception as exc:
        check_run = QualityCheckRun(
            organization_id=org_id,
            rule_id=rule.id,
            dataset_id=rule.dataset_id,
            status=RuleCheckStatus.ERROR.value,
            error_message=str(exc),
        )
    else:
        check_run = QualityCheckRun(
            organization_id=org_id,
            rule_id=rule.id,
            dataset_id=rule.dataset_id,
            status=outcome.status.value,
            measured_value=outcome.measured_value,
            expected_value=outcome.expected_value,
            details=outcome.details,
            error_message=outcome.error_message,
        )

    db.add(check_run)
    db.commit()
    db.refresh(check_run)
    return check_run


def list_rule_runs(db: Session, org_id: UUID, rule_id: UUID) -> list[QualityCheckRun]:
    get_org_rule(db, org_id, rule_id)
    return list(
        db.scalars(
            select(QualityCheckRun)
            .where(
                QualityCheckRun.rule_id == rule_id,
                QualityCheckRun.organization_id == org_id,
            )
            .order_by(QualityCheckRun.executed_at.desc())
        ).all()
    )
