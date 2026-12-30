"""Add profiling_runs and column_profiles tables.

Revision ID: 0003_profiling_runs
Revises: 0002_sources_datasets_schemas
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_profiling_runs"
down_revision: str | None = "0002_sources_datasets_schemas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "profiling_runs",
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
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("row_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("column_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_profiling_runs_org_dataset_time",
        "profiling_runs",
        ["organization_id", "dataset_id", "started_at"],
    )

    op.create_table(
        "column_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "profiling_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiling_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("column_name", sa.String(length=160), nullable=False),
        sa.Column("inferred_type", sa.String(length=40), nullable=False),
        sa.Column("native_type", sa.String(length=80), nullable=False),
        sa.Column("null_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("null_percentage", sa.Float(), nullable=False, server_default="0"),
        sa.Column("distinct_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("duplicate_percentage", sa.Float(), nullable=False, default=0.0),
        sa.Column("numeric_stats", sa.JSON(), nullable=True),
        sa.Column("top_values", sa.JSON(), nullable=True),
    )
    op.create_index("ix_column_profiles_run_id", "column_profiles", ["profiling_run_id"])


def downgrade() -> None:
    op.drop_index("ix_column_profiles_run_id", table_name="column_profiles")
    op.drop_table("column_profiles")
    op.drop_index("ix_profiling_runs_org_dataset_time", table_name="profiling_runs")
    op.drop_table("profiling_runs")
