"""Add quality_rules and quality_check_runs tables.

Revision ID: 0004_quality_rules
Revises: 0003_profiling_runs
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_quality_rules"
down_revision: str | None = "0003_profiling_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "quality_rules",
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
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("column_name", sa.String(length=160), nullable=True),
        sa.Column("rule_type", sa.String(length=64), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("frequency_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_quality_rules_org_dataset", "quality_rules", ["organization_id", "dataset_id"])

    op.create_table(
        "quality_check_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rule_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("quality_rules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "dataset_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("monitored_datasets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("measured_value", sa.String(length=255), nullable=True),
        sa.Column("expected_value", sa.String(length=255), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_quality_check_runs_org_dataset_time",
        "quality_check_runs",
        ["organization_id", "dataset_id", "executed_at"],
    )
    op.create_index("ix_quality_check_runs_rule_time", "quality_check_runs", ["rule_id", "executed_at"])


def downgrade() -> None:
    op.drop_index("ix_quality_check_runs_rule_time", table_name="quality_check_runs")
    op.drop_index("ix_quality_check_runs_org_dataset_time", table_name="quality_check_runs")
    op.drop_table("quality_check_runs")
    op.drop_index("ix_quality_rules_org_dataset", table_name="quality_rules")
    op.drop_table("quality_rules")
