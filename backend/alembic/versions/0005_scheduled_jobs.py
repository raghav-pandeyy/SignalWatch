"""Add scheduled_jobs table.

Revision ID: 0005_scheduled_jobs
Revises: 0004_quality_rules
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_scheduled_jobs"
down_revision: str | None = "0004_quality_rules"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scheduled_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "dataset_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("monitored_datasets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("job_type", sa.String(length=48), nullable=False),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index("ix_scheduled_jobs_org_started", "scheduled_jobs", ["organization_id", "started_at"])
    op.create_index("ix_scheduled_jobs_dataset_started", "scheduled_jobs", ["dataset_id", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_scheduled_jobs_dataset_started", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_org_started", table_name="scheduled_jobs")
    op.drop_table("scheduled_jobs")
