from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.encryption import decrypt_secret, encrypt_secret
from app.modules.datasets.models import MonitoredDataset, SchemaVersion
from app.modules.schema_drift.detector import diff_schemas
from app.modules.sources.csv_handler import save_csv_bytes, validate_and_parse_csv
from app.modules.sources.models import DataSource, SourceStatus, SourceType
from app.modules.sources.postgres_connector import (
    discover_postgres_tables,
    test_postgres_connection,
)
from app.modules.sources.schemas import (
    ConnectionTestResponse,
    DataSourceUpdate,
    DiscoveredTable,
    PostgresSourceCreate,
)
from app.modules.sources.security import validate_host_ssrf


def create_postgres_source(
    db: Session, org_id: UUID, payload: PostgresSourceCreate
) -> DataSource:
    validate_host_ssrf(payload.host)
    config = {
        "host": payload.host.strip(),
        "port": payload.port,
        "database": payload.database.strip(),
        "username": payload.username.strip(),
        "sslmode": payload.sslmode,
    }
    source = DataSource(
        organization_id=org_id,
        name=payload.name.strip(),
        source_type=SourceType.POSTGRES.value,
        connection_config=config,
        encrypted_credentials=encrypt_secret(payload.password),
        status=SourceStatus.ACTIVE.value,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


def get_org_source(db: Session, org_id: UUID, source_id: UUID) -> DataSource:
    source = db.scalar(
        select(DataSource).where(
            DataSource.id == source_id,
            DataSource.organization_id == org_id,
        )
    )
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Data source not found.")
    return source


def list_org_sources(db: Session, org_id: UUID) -> list[DataSource]:
    return list(
        db.scalars(
            select(DataSource)
            .where(DataSource.organization_id == org_id)
            .order_by(DataSource.created_at.desc())
        ).all()
    )


def update_org_source(
    db: Session, org_id: UUID, source_id: UUID, payload: DataSourceUpdate
) -> DataSource:
    source = get_org_source(db, org_id, source_id)
    if payload.name is not None:
        source.name = payload.name.strip()
    if payload.status is not None:
        source.status = payload.status.value
    db.commit()
    db.refresh(source)
    return source


def delete_org_source(db: Session, org_id: UUID, source_id: UUID) -> None:
    source = get_org_source(db, org_id, source_id)
    db.delete(source)
    db.commit()


def test_saved_source(db: Session, org_id: UUID, source_id: UUID) -> ConnectionTestResponse:
    source = get_org_source(db, org_id, source_id)
    if source.source_type != SourceType.POSTGRES.value:
        return ConnectionTestResponse(ok=True, message="CSV source is available.", latency_ms=0.0)
    password = decrypt_secret(source.encrypted_credentials or "")
    ok, msg, latency = test_postgres_connection(source.connection_config, password)
    source.last_tested_at = datetime.now(UTC)
    source.status = SourceStatus.ACTIVE.value if ok else SourceStatus.ERROR.value
    db.commit()
    return ConnectionTestResponse(ok=ok, message=msg, latency_ms=latency)


def discover_source_tables(db: Session, org_id: UUID, source_id: UUID) -> list[DiscoveredTable]:
    source = get_org_source(db, org_id, source_id)
    if source.source_type == SourceType.CSV.value:
        datasets = db.scalars(
            select(MonitoredDataset).where(MonitoredDataset.data_source_id == source.id)
        ).all()
        tables: list[DiscoveredTable] = []
        for ds in datasets:
            latest = ds.schema_versions[0] if ds.schema_versions else None
            tables.append(
                DiscoveredTable(
                    schema_name=ds.schema_name,
                    table_name=ds.table_name,
                    columns=latest.columns_snapshot if latest else [],
                )
            )
        return tables

    password = decrypt_secret(source.encrypted_credentials or "")
    raw_tables = discover_postgres_tables(source.connection_config, password)
    return [DiscoveredTable.model_validate(t) for t in raw_tables]


async def create_csv_source_and_dataset(
    db: Session,
    org_id: UUID,
    name: str,
    file: UploadFile,
) -> tuple[DataSource, MonitoredDataset]:
    raw_bytes, columns_schema, row_count = await validate_and_parse_csv(file)
    source = DataSource(
        organization_id=org_id,
        name=name.strip(),
        source_type=SourceType.CSV.value,
        connection_config={"filename": file.filename or "upload.csv", "initial_rows": row_count},
        encrypted_credentials=None,
        status=SourceStatus.ACTIVE.value,
    )
    db.add(source)
    db.flush()

    stored_path = save_csv_bytes(org_id, source.id, raw_bytes)
    table_name = (file.filename or "upload.csv").rsplit(".", 1)[0][:120]
    dataset = MonitoredDataset(
        organization_id=org_id,
        data_source_id=source.id,
        schema_name="csv",
        table_name=table_name,
        display_name=name.strip(),
        file_path=stored_path,
    )
    db.add(dataset)
    db.flush()

    db.add(
        SchemaVersion(
            organization_id=org_id,
            dataset_id=dataset.id,
            version_number=1,
            columns_snapshot=columns_schema,
            diff_from_previous=None,
            has_breaking_change=False,
        )
    )
    db.commit()
    db.refresh(source)
    db.refresh(dataset)
    return source, dataset


async def upload_new_csv_version(
    db: Session,
    org_id: UUID,
    source_id: UUID,
    file: UploadFile,
) -> MonitoredDataset:
    source = get_org_source(db, org_id, source_id)
    if source.source_type != SourceType.CSV.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New CSV version can only be uploaded to a CSV data source.",
        )
    raw_bytes, columns_schema, row_count = await validate_and_parse_csv(file)
    dataset = db.scalar(
        select(MonitoredDataset).where(
            MonitoredDataset.data_source_id == source.id,
            MonitoredDataset.organization_id == org_id,
        )
    )
    if not dataset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CSV dataset not found.")

    stored_path = save_csv_bytes(org_id, source.id, raw_bytes)
    dataset.file_path = stored_path
    source.connection_config = {"filename": file.filename or "upload.csv", "initial_rows": row_count}

    latest_version = dataset.schema_versions[0] if dataset.schema_versions else None
    next_version = (latest_version.version_number + 1) if latest_version else 1
    diff = None
    breaking = False
    if latest_version:
        diff, _, breaking = diff_schemas(latest_version.columns_snapshot, columns_schema)
    db.add(
        SchemaVersion(
            organization_id=org_id,
            dataset_id=dataset.id,
            version_number=next_version,
            columns_snapshot=columns_schema,
            diff_from_previous=diff,
            has_breaking_change=breaking,
        )
    )
    db.commit()
    db.refresh(dataset)
    return dataset
