from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.profiling.schemas import (
    ProfilingComparisonOut,
    ProfilingRunDetailOut,
    ProfilingRunSummaryOut,
)
from app.modules.profiling.service import (
    compare_profiling_runs,
    get_dataset_profiling_run,
    list_dataset_profiling_runs,
    run_dataset_profiling,
)

router = APIRouter(prefix="/datasets", tags=["Profiling"])


@router.post(
    "/{dataset_id}/profile",
    response_model=ProfilingRunDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def trigger_profiling(
    dataset_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.DATA_ENGINEER)),
    db: Session = Depends(get_db),
) -> ProfilingRunDetailOut:
    run = run_dataset_profiling(db, ctx.organization.id, dataset_id)
    return ProfilingRunDetailOut.model_validate(run)


@router.get("/{dataset_id}/profiles", response_model=list[ProfilingRunSummaryOut])
def list_profiles(
    dataset_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[ProfilingRunSummaryOut]:
    return [
        ProfilingRunSummaryOut.model_validate(r)
        for r in list_dataset_profiling_runs(db, ctx.organization.id, dataset_id)
    ]


@router.get("/{dataset_id}/profiles/compare", response_model=ProfilingComparisonOut)
def compare_profiles(
    dataset_id: UUID,
    run_a: UUID = Query(...),
    run_b: UUID = Query(...),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> ProfilingComparisonOut:
    return compare_profiling_runs(db, ctx.organization.id, dataset_id, run_a, run_b)


@router.get("/{dataset_id}/profiles/{run_id}", response_model=ProfilingRunDetailOut)
def get_profile(
    dataset_id: UUID,
    run_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> ProfilingRunDetailOut:
    run = get_dataset_profiling_run(db, ctx.organization.id, dataset_id, run_id)
    return ProfilingRunDetailOut.model_validate(run)
