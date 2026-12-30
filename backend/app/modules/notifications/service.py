from abc import ABC, abstractmethod
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.auth.models import OrganizationMembership
from app.modules.incidents.models import Incident
from app.modules.notifications.models import Notification


class NotificationChannel(ABC):
    """Extensible notification channel interface (IN_APP, future Email/Slack/Webhook)."""

    @abstractmethod
    def dispatch(self, db: Session, incident: Incident, user_ids: list[UUID]) -> list[Notification]:
        """Deliver notifications for an incident to target users."""


class InAppNotificationChannel(NotificationChannel):
    def dispatch(self, db: Session, incident: Incident, user_ids: list[UUID]) -> list[Notification]:
        created: list[Notification] = []
        for uid in user_ids:
            # Deduplicate: skip if an unread notification already exists for this user + incident
            existing = db.scalar(
                select(Notification).where(
                    Notification.organization_id == incident.organization_id,
                    Notification.user_id == uid,
                    Notification.incident_id == incident.id,
                    Notification.is_read.is_(False),
                )
            )
            if existing:
                continue
            notif = Notification(
                organization_id=incident.organization_id,
                user_id=uid,
                incident_id=incident.id,
                channel="IN_APP",
                severity=incident.severity,
                title=incident.title,
                message=incident.description,
            )
            db.add(notif)
            created.append(notif)
        db.commit()
        return created


def notify_incident_created(db: Session, incident: Incident) -> list[Notification]:
    """Notify all organization members when a new incident is created."""
    member_ids = list(
        db.scalars(
            select(OrganizationMembership.user_id).where(
                OrganizationMembership.organization_id == incident.organization_id
            )
        ).all()
    )
    if not member_ids:
        return []
    return InAppNotificationChannel().dispatch(db, incident, member_ids)


def list_user_notifications(
    db: Session, org_id: UUID, user_id: UUID, unread_only: bool = False
) -> list[Notification]:
    stmt = select(Notification).where(
        Notification.organization_id == org_id,
        Notification.user_id == user_id,
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    return list(db.scalars(stmt.order_by(Notification.created_at.desc()).limit(100)).all())


def mark_notification_read(
    db: Session, org_id: UUID, user_id: UUID, notification_id: UUID
) -> Notification:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.organization_id == org_id,
            Notification.user_id == user_id,
        )
    )
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif


def mark_all_notifications_read(db: Session, org_id: UUID, user_id: UUID) -> int:
    res = db.execute(
        update(Notification)
        .where(
            Notification.organization_id == org_id,
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True)
    )
    db.commit()
    return int(res.rowcount or 0)
