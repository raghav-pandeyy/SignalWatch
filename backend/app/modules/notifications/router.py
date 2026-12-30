from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import OrgContext, require_role
from app.modules.auth.models import OrganizationRole
from app.modules.notifications.schemas import NotificationOut
from app.modules.notifications.service import (
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=list[NotificationOut])
def get_notifications(
    unread_only: bool = Query(default=False),
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    return [
        NotificationOut.model_validate(n)
        for n in list_user_notifications(
            db, ctx.organization.id, ctx.user.id, unread_only=unread_only
        )
    ]


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def read_notification(
    notification_id: UUID,
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> NotificationOut:
    return NotificationOut.model_validate(
        mark_notification_read(db, ctx.organization.id, ctx.user.id, notification_id)
    )


@router.post("/read-all", response_model=dict)
def read_all_notifications(
    ctx: OrgContext = Depends(require_role(OrganizationRole.VIEWER)),
    db: Session = Depends(get_db),
) -> dict:
    updated = mark_all_notifications_read(db, ctx.organization.id, ctx.user.id)
    return {"marked_read": updated}
