from datetime import UTC, datetime
from enum import Enum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

if TYPE_CHECKING:
    from app.modules.sources.models import DataSource


def utcnow() -> datetime:
    return datetime.now(UTC)


class HealthStatus(str, Enum):
    UNKNOWN = "UNKNOWN"
    HEALTHY = "HEALTHY"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class MonitoredDataset(Base):
    """A selected PostgreSQL table or uploaded CSV dataset monitored by SignalWatch."""

    __tablename__ = "monitored_datasets"
    __table_args__ = (
        UniqueConstraint(
            "data_source_id", "schema_name", "table_name", name="uq_dataset_source_schema_table"
        ),
        Index("ix_monitored_datasets_org_id", "organization_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    data_source_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False
    )
    schema_name: Mapped[str] = mapped_column(String(120), nullable=False, default="public")
    table_name: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    monitoring_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    check_interval_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    health_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=HealthStatus.UNKNOWN.value
    )
    last_profiled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    data_source: Mapped["DataSource"] = relationship(back_populates="datasets")  # type: ignore[name-defined]
    schema_versions: Mapped[list["SchemaVersion"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        order_by="SchemaVersion.version_number.desc()",
    )


class SchemaVersion(Base):
    """Immutable snapshot of a dataset's column schema and diff from previous version."""

    __tablename__ = "schema_versions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "version_number", name="uq_schema_version_number"),
        Index("ix_schema_versions_org_dataset", "organization_id", "dataset_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    dataset_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("monitored_datasets.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    columns_snapshot: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    diff_from_previous: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    has_breaking_change: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    dataset: Mapped["MonitoredDataset"] = relationship(back_populates="schema_versions")
