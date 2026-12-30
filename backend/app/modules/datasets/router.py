from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.datasets.schemas import (
    DatasetOut,
    DatasetSelectRequest,
    DatasetUpdateRequest,
    SchemaVersionOut,
)
from app.modules.datasets.service import (
    get_dataset_latest_schema,
    get_dataset_schema_history,
    get_org_dataset,
    list_org_datasets,
    register_monitored_dataset,
    update_org_dataset,
)

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.post("", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
def select_dataset(
    payload: DatasetSelectRequest,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> DatasetOut:
    ds = register_monitored_dataset(db, ctx.organization.id, payload)
    return DatasetOut.model_validate(ds)


@router.get("", response_model=list[DatasetOut])
def list_datasets(
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[DatasetOut]:
    return [DatasetOut.model_validate(d) for d in list_org_datasets(db, ctx.organization.id)]


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(
    dataset_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> DatasetOut:
    return DatasetOut.model_validate(get_org_dataset(db, ctx.organization.id, dataset_id))


@router.patch("/{dataset_id}", response_model=DatasetOut)
def patch_dataset(
    dataset_id: UUID,
    payload: DatasetUpdateRequest,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> DatasetOut:
    return DatasetOut.model_validate(
        update_org_dataset(db, ctx.organization.id, dataset_id, payload)
    )


@router.get("/{dataset_id}/schema", response_model=SchemaVersionOut)
def get_schema(
    dataset_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> SchemaVersionOut:
    return SchemaVersionOut.model_validate(
        get_dataset_latest_schema(db, ctx.organization.id, dataset_id)
    )


@router.get("/{dataset_id}/schema/history", response_model=list[SchemaVersionOut])
def get_schema_history(
    dataset_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[SchemaVersionOut]:
    return [
        SchemaVersionOut.model_validate(sv)
        for sv in get_dataset_schema_history(db, ctx.organization.id, dataset_id)
    ]
