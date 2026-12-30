from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.datasets.schemas import DatasetOut
from app.modules.sources.postgres_connector import test_postgres_connection
from app.modules.sources.schemas import (
    ConnectionTestResponse,
    DataSourceOut,
    DataSourceUpdate,
    DiscoveredTable,
    PostgresConnectionTestRequest,
    PostgresSourceCreate,
)
from app.modules.sources.service import (
    create_csv_source_and_dataset,
    create_postgres_source,
    delete_org_source,
    discover_source_tables,
    get_org_source,
    list_org_sources,
    test_saved_source,
    update_org_source,
    upload_new_csv_version,
)

router = APIRouter(prefix="/sources", tags=["Data Sources"])


@router.post("/postgres", response_model=DataSourceOut, status_code=status.HTTP_201_CREATED)
def register_postgres_source(
    payload: PostgresSourceCreate,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> DataSourceOut:
    source = create_postgres_source(db, ctx.organization.id, payload)
    return DataSourceOut.model_validate(source)


@router.post("/postgres/test", response_model=ConnectionTestResponse)
def test_postgres_pre_save(
    payload: PostgresConnectionTestRequest,
    _ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
) -> ConnectionTestResponse:
    ok, msg, latency = test_postgres_connection(payload.model_dump(exclude={"password"}), payload.password)
    return ConnectionTestResponse(ok=ok, message=msg, latency_ms=latency)


@router.post("/{source_id}/test", response_model=ConnectionTestResponse)
def test_existing_source(
    source_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> ConnectionTestResponse:
    return test_saved_source(db, ctx.organization.id, source_id)


@router.post("/csv", response_model=dict, status_code=status.HTTP_201_CREATED)
async def upload_csv_source(
    name: str = Form(..., min_length=2, max_length=120),
    file: UploadFile = File(...),
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> dict:
    source, dataset = await create_csv_source_and_dataset(db, ctx.organization.id, name, file)
    return {
        "source": DataSourceOut.model_validate(source),
        "dataset": DatasetOut.model_validate(dataset),
    }


@router.post("/{source_id}/csv/upload", response_model=DatasetOut)
async def reupload_csv_version(
    source_id: UUID,
    file: UploadFile = File(...),
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> DatasetOut:
    dataset = await upload_new_csv_version(db, ctx.organization.id, source_id, file)
    return DatasetOut.model_validate(dataset)


@router.get("", response_model=list[DataSourceOut])
def list_sources(
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[DataSourceOut]:
    return [DataSourceOut.model_validate(s) for s in list_org_sources(db, ctx.organization.id)]


@router.get("/{source_id}", response_model=DataSourceOut)
def get_source(
    source_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> DataSourceOut:
    return DataSourceOut.model_validate(get_org_source(db, ctx.organization.id, source_id))


@router.patch("/{source_id}", response_model=DataSourceOut)
def patch_source(
    source_id: UUID,
    payload: DataSourceUpdate,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> DataSourceOut:
    return DataSourceOut.model_validate(update_org_source(db, ctx.organization.id, source_id, payload))


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_source(
    source_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    delete_org_source(db, ctx.organization.id, source_id)


@router.post("/{source_id}/discover", response_model=list[DiscoveredTable])
def discover_datasets(
    source_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> list[DiscoveredTable]:
    return discover_source_tables(db, ctx.organization.id, source_id)
