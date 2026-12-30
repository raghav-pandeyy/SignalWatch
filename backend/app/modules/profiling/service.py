from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.encryption import decrypt_secret
from app.modules.datasets.models import SchemaVersion
from app.modules.datasets.service import get_org_dataset
from app.modules.profiling.csv_profiler import profile_csv_file
from app.modules.profiling.models import ColumnProfile, ProfilingRun, ProfilingStatus
from app.modules.profiling.pg_profiler import profile_postgres_table
from app.modules.profiling.schemas import ColumnComparisonOut, ProfilingComparisonOut
from app.modules.sources.models import SourceType


def run_dataset_profiling(db: Session, org_id: UUID, dataset_id: UUID) -> ProfilingRun:
    dataset = get_org_dataset(db, org_id, dataset_id)
    source = dataset.data_source

    run = ProfilingRun(
        organization_id=org_id,
        dataset_id=dataset.id,
        status=ProfilingStatus.RUNNING.value,
    )
    db.add(run)
    db.flush()

    try:
        if source.source_type == SourceType.CSV.value:
            if not dataset.file_path:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="CSV file path is missing for this dataset.",
                )
            result = profile_csv_file(dataset.file_path)
        else:
            latest_schema = db.scalar(
                select(SchemaVersion)
                .where(
                    SchemaVersion.dataset_id == dataset.id,
                    SchemaVersion.organization_id == org_id,
                )
                .order_by(SchemaVersion.version_number.desc())
            )
            columns = latest_schema.columns_snapshot if latest_schema else []
            password = decrypt_secret(source.encrypted_credentials or "")
            result = profile_postgres_table(
                source.connection_config,
                password,
                dataset.schema_name,
                dataset.table_name,
                columns,
            )

        run.row_count = result["row_count"]
        run.column_count = result["column_count"]
        run.size_bytes = result.get("size_bytes")
        run.status = ProfilingStatus.COMPLETED.value
        run.completed_at = datetime.now(UTC)

        for col in result["columns"]:
            db.add(
                ColumnProfile(
                    profiling_run_id=run.id,
                    column_name=col["column_name"],
                    inferred_type=col["inferred_type"],
                    native_type=col["native_type"],
                    null_count=col["null_count"],
                    null_percentage=col["null_percentage"],
                    distinct_count=col["distinct_count"],
                    duplicate_percentage=col["duplicate_percentage"],
                    numeric_stats=col.get("numeric_stats"),
                    top_values=col.get("top_values"),
                )
            )

        dataset.last_profiled_at = run.completed_at
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        run.status = ProfilingStatus.FAILED.value
        run.error_message = str(exc)
        run.completed_at = datetime.now(UTC)
        db.commit()

    loaded = db.scalar(
        select(ProfilingRun)
        .options(selectinload(ProfilingRun.column_profiles))
        .where(ProfilingRun.id == run.id)
    )
    assert loaded is not None
    return loaded


def list_dataset_profiling_runs(db: Session, org_id: UUID, dataset_id: UUID) -> list[ProfilingRun]:
    get_org_dataset(db, org_id, dataset_id)
    return list(
        db.scalars(
            select(ProfilingRun)
            .where(
                ProfilingRun.dataset_id == dataset_id,
                ProfilingRun.organization_id == org_id,
            )
            .order_by(ProfilingRun.started_at.desc())
        ).all()
    )


def get_dataset_profiling_run(
    db: Session, org_id: UUID, dataset_id: UUID, run_id: UUID
) -> ProfilingRun:
    get_org_dataset(db, org_id, dataset_id)
    run = db.scalar(
        select(ProfilingRun)
        .options(selectinload(ProfilingRun.column_profiles))
        .where(
            ProfilingRun.id == run_id,
            ProfilingRun.dataset_id == dataset_id,
            ProfilingRun.organization_id == org_id,
        )
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profiling run not found.")
    return run


def compare_profiling_runs(
    db: Session, org_id: UUID, dataset_id: UUID, run_a_id: UUID, run_b_id: UUID
) -> ProfilingComparisonOut:
    run_a = get_dataset_profiling_run(db, org_id, dataset_id, run_a_id)
    run_b = get_dataset_profiling_run(db, org_id, dataset_id, run_b_id)

    cols_a = {c.column_name: c for c in run_a.column_profiles}
    cols_b = {c.column_name: c for c in run_b.column_profiles}
    all_names = sorted(set(cols_a.keys()) | set(cols_b.keys()))

    comparisons: list[ColumnComparisonOut] = []
    for name in all_names:
        ca = cols_a.get(name)
        cb = cols_b.get(name)
        null_a = ca.null_percentage if ca else None
        null_b = cb.null_percentage if cb else None
        delta = round(null_b - null_a, 2) if (null_a is not None and null_b is not None) else None
        comparisons.append(
            ColumnComparisonOut(
                column_name=name,
                null_pct_before=null_a,
                null_pct_after=null_b,
                null_pct_delta=delta,
                distinct_before=ca.distinct_count if ca else None,
                distinct_after=cb.distinct_count if cb else None,
            )
        )

    return ProfilingComparisonOut(
        run_a_id=run_a.id,
        run_b_id=run_b.id,
        row_count_before=run_a.row_count,
        row_count_after=run_b.row_count,
        row_count_delta=run_b.row_count - run_a.row_count,
        column_count_before=run_a.column_count,
        column_count_after=run_b.column_count,
        columns=comparisons,
    )
