from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ProfilingStatus(str, Enum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ProfilingRun(Base):
    """Dataset-level profiling execution snapshot."""

    __tablename__ = "profiling_runs"
    __table_args__ = (
        Index("ix_profiling_runs_org_dataset_time", "organization_id", "dataset_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    dataset_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("monitored_datasets.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ProfilingStatus.COMPLETED.value
    )
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    column_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    column_profiles: Mapped[list["ColumnProfile"]] = relationship(
        back_populates="profiling_run", cascade="all, delete-orphan"
    )


class ColumnProfile(Base):
    """Column-level statistical profile belonging to a ProfilingRun."""

    __tablename__ = "column_profiles"
    __table_args__ = (Index("ix_column_profiles_run_id", "profiling_run_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    profiling_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("profiling_runs.id", ondelete="CASCADE"), nullable=False
    )
    column_name: Mapped[str] = mapped_column(String(160), nullable=False)
    inferred_type: Mapped[str] = mapped_column(String(40), nullable=False)
    native_type: Mapped[str] = mapped_column(String(80), nullable=False)
    null_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    null_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    distinct_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    duplicate_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    numeric_stats: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    top_values: Mapped[list | None] = mapped_column(JSON, nullable=True)

    profiling_run: Mapped["ProfilingRun"] = relationship(back_populates="column_profiles")
