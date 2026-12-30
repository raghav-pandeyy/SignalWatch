"""Add metric_observations and anomaly_detections tables.

Revision ID: 0006_metrics_and_anomalies
Revises: 0005_scheduled_jobs
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_metrics_and_anomalies"
down_revision: str | None = "0005_scheduled_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "metric_observations",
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
        sa.Column("metric_name", sa.String(length=80), nullable=False),
        sa.Column("column_name", sa.String(length=160), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_metric_obs_lookup",
        "metric_observations",
        ["organization_id", "dataset_id", "metric_name", "column_name", "observed_at"],
    )

    op.create_table(
        "anomaly_detections",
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
        sa.Column("metric_name", sa.String(length=80), nullable=False),
        sa.Column("column_name", sa.String(length=160), nullable=False),
        sa.Column("observed_value", sa.Float(), nullable=False),
        sa.Column("expected_baseline", sa.Float(), nullable=False),
        sa.Column("deviation_score", sa.Float(), nullable=False),
        sa.Column("detection_method", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("supporting_evidence", sa.JSON(), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_anomalies_org_dataset_time",
        "anomaly_detections",
        ["organization_id", "dataset_id", "detected_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_anomalies_org_dataset_time", table_name="anomaly_detections")
    op.drop_table("anomaly_detections")
    op.drop_index("ix_metric_obs_lookup", table_name="metric_observations")
    op.drop_table("metric_observations")
