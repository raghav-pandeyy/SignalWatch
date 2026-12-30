"""Add data_sources, monitored_datasets, and schema_versions tables.

Revision ID: 0002_sources_datasets_schemas
Revises: 0001_initial_auth_and_orgs
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_sources_datasets_schemas"
down_revision: str | None = "0001_initial_auth_and_orgs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("source_type", sa.String(length=24), nullable=False),
        sa.Column("connection_config", sa.JSON(), nullable=False),
        sa.Column("encrypted_credentials", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_data_sources_org_id", "data_sources", ["organization_id"])

    op.create_table(
        "monitored_datasets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "data_source_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("schema_name", sa.String(length=120), nullable=False),
        sa.Column("table_name", sa.String(length=160), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=True),
        sa.Column("monitoring_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("check_interval_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("health_status", sa.String(length=24), nullable=False),
        sa.Column("last_profiled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "data_source_id", "schema_name", "table_name", name="uq_dataset_source_schema_table"
        ),
    )
    op.create_index("ix_monitored_datasets_org_id", "monitored_datasets", ["organization_id"])

    op.create_table(
        "schema_versions",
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
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("columns_snapshot", sa.JSON(), nullable=False),
        sa.Column("diff_from_previous", sa.JSON(), nullable=True),
        sa.Column("has_breaking_change", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("dataset_id", "version_number", name="uq_schema_version_number"),
    )
    op.create_index(
        "ix_schema_versions_org_dataset", "schema_versions", ["organization_id", "dataset_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_schema_versions_org_dataset", table_name="schema_versions")
    op.drop_table("schema_versions")
    op.drop_index("ix_monitored_datasets_org_id", table_name="monitored_datasets")
    op.drop_table("monitored_datasets")
    op.drop_index("ix_data_sources_org_id", table_name="data_sources")
    op.drop_table("data_sources")
