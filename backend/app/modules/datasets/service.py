from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.encryption import decrypt_secret
from app.modules.datasets.models import MonitoredDataset, SchemaVersion
from app.modules.datasets.schemas import DatasetSelectRequest, DatasetUpdateRequest
from app.modules.sources.models import SourceType
from app.modules.sources.postgres_connector import discover_postgres_tables
from app.modules.sources.security import validate_sql_identifier
from app.modules.sources.service import get_org_source


def register_monitored_dataset(
    db: Session, org_id: UUID, payload: DatasetSelectRequest
) -> MonitoredDataset:
    source = get_org_source(db, org_id, payload.data_source_id)
    validate_sql_identifier(payload.schema_name, "schema")
    validate_sql_identifier(payload.table_name, "table")

    existing = db.scalar(
        select(MonitoredDataset).where(
            MonitoredDataset.data_source_id == source.id,
            MonitoredDataset.schema_name == payload.schema_name,
            MonitoredDataset.table_name == payload.table_name,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dataset is already registered for monitoring.",
        )

    columns_snapshot = payload.columns_snapshot
    if not columns_snapshot and source.source_type == SourceType.POSTGRES.value:
        password = decrypt_secret(source.encrypted_credentials or "")
        discovered = discover_postgres_tables(source.connection_config, password)
        for tbl in discovered:
            if tbl["schema_name"] == payload.schema_name and tbl["table_name"] == payload.table_name:
                columns_snapshot = tbl["columns"]
                break

    dataset = MonitoredDataset(
        organization_id=org_id,
        data_source_id=source.id,
        schema_name=payload.schema_name,
        table_name=payload.table_name,
        display_name=(payload.display_name or f"{payload.schema_name}.{payload.table_name}").strip(),
        check_interval_minutes=payload.check_interval_minutes,
    )
    db.add(dataset)
    db.flush()

    db.add(
        SchemaVersion(
            organization_id=org_id,
            dataset_id=dataset.id,
            version_number=1,
            columns_snapshot=columns_snapshot,
            diff_from_previous=None,
            has_breaking_change=False,
        )
    )
    db.commit()
    db.refresh(dataset)
    return dataset


def list_org_datasets(db: Session, org_id: UUID) -> list[MonitoredDataset]:
    return list(
        db.scalars(
            select(MonitoredDataset)
            .where(MonitoredDataset.organization_id == org_id)
            .order_by(MonitoredDataset.created_at.desc())
        ).all()
    )


def get_org_dataset(db: Session, org_id: UUID, dataset_id: UUID) -> MonitoredDataset:
    dataset = db.scalar(
        select(MonitoredDataset).where(
            MonitoredDataset.id == dataset_id,
            MonitoredDataset.organization_id == org_id,
        )
    )
    if not dataset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    return dataset


def update_org_dataset(
    db: Session, org_id: UUID, dataset_id: UUID, payload: DatasetUpdateRequest
) -> MonitoredDataset:
    dataset = get_org_dataset(db, org_id, dataset_id)
    if payload.display_name is not None:
        dataset.display_name = payload.display_name.strip()
    if payload.monitoring_enabled is not None:
        dataset.monitoring_enabled = payload.monitoring_enabled
    if payload.check_interval_minutes is not None:
        dataset.check_interval_minutes = payload.check_interval_minutes
    db.commit()
    db.refresh(dataset)
    return dataset


def get_dataset_latest_schema(db: Session, org_id: UUID, dataset_id: UUID) -> SchemaVersion:
    get_org_dataset(db, org_id, dataset_id)
    latest = db.scalar(
        select(SchemaVersion)
        .where(
            SchemaVersion.dataset_id == dataset_id,
            SchemaVersion.organization_id == org_id,
        )
        .order_by(SchemaVersion.version_number.desc())
    )
    if not latest:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schema version not found.")
    return latest


def get_dataset_schema_history(db: Session, org_id: UUID, dataset_id: UUID) -> list[SchemaVersion]:
    get_org_dataset(db, org_id, dataset_id)
    return list(
        db.scalars(
            select(SchemaVersion)
            .where(
                SchemaVersion.dataset_id == dataset_id,
                SchemaVersion.organization_id == org_id,
            )
            .order_by(SchemaVersion.version_number.desc())
        ).all()
    )
