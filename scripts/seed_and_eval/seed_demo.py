"""Reproducible demonstration data & synthetic anomaly generator for SignalWatch.

Run from backend/:
    python ../scripts/seed_and_eval/seed_demo.py
"""

import io
import os
import random
import sys
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import SessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.modules.ai_investigation.providers import MockAIProvider  # noqa: E402
from app.modules.ai_investigation.service import run_incident_investigation  # noqa: E402
from app.modules.auth.models import (  # noqa: E402
    Organization,
    OrganizationMembership,
    OrganizationRole,
    User,
)
from app.modules.incidents.models import Incident  # noqa: E402
from app.modules.rules.models import RuleSeverity  # noqa: E402
from app.modules.rules.schemas import QualityRuleCreate  # noqa: E402
from app.modules.rules.service import create_quality_rule  # noqa: E402
from app.modules.sources.csv_handler import save_csv_bytes, validate_and_parse_csv  # noqa: E402
from app.modules.sources.models import DataSource, SourceStatus, SourceType  # noqa: E402
from app.modules.datasets.models import MonitoredDataset, SchemaVersion  # noqa: E402
from app.workers.tasks import execute_dataset_monitoring_pipeline  # noqa: E402


def generate_orders_csv(rows: int = 200, null_rate: float = 0.01, seed: int = 42) -> bytes:
    rng = random.Random(seed)
    lines = ["order_id,customer_email,amount,status,created_at"]
    for i in range(1, rows + 1):
        email = "" if rng.random() < null_rate else f"user{i}@example.com"
        amt = round(max(5.0, rng.gauss(120.0, 30.0)), 2)
        status = rng.choice(["PAID", "PENDING", "SHIPPED"])
        lines.append(f"{i},{email},{amt},{status},2026-12-{(i % 28) + 1:02d}")
    return ("\n".join(lines) + "\n").encode("utf-8")


async def seed_demo_environment(db: Session) -> dict:
    """Seed Acme Data Engineering org, 3 role users, synthetic datasets, rules, and incidents."""
    existing_org = db.scalar(select(Organization).where(Organization.slug == "acme-demo"))
    if existing_org:
        return {"status": "already_seeded", "organization_id": str(existing_org.id)}

    org = Organization(name="Acme Data Engineering", slug="acme-demo")
    db.add(org)
    db.flush()

    demo_users = [
        ("admin@demo.signalwatch.io", "Alice Admin", OrganizationRole.ADMIN),
        ("engineer@demo.signalwatch.io", "Evan Engineer", OrganizationRole.DATA_ENGINEER),
        ("viewer@demo.signalwatch.io", "Vera Viewer", OrganizationRole.VIEWER),
    ]
    for email, full_name, role in demo_users:
        user = User(
            email=email,
            password_hash=hash_password("DemoPass123!"),
            full_name=full_name,
        )
        db.add(user)
        db.flush()
        db.add(
            OrganizationMembership(
                organization_id=org.id,
                user_id=user.id,
                role=role.value,
            )
        )
    db.commit()

    # Create synthetic CSV dataset
    csv_bytes = generate_orders_csv(rows=200, null_rate=0.01, seed=42)
    upload = UploadFile(filename="orders_daily.csv", file=io.BytesIO(csv_bytes))
    raw_bytes, cols_schema, row_count = await validate_and_parse_csv(upload)

    source = DataSource(
        organization_id=org.id,
        name="Orders Daily Feed (CSV)",
        source_type=SourceType.CSV.value,
        connection_config={"filename": "orders_daily.csv", "initial_rows": row_count},
        status=SourceStatus.ACTIVE.value,
    )
    db.add(source)
    db.flush()

    stored_path = save_csv_bytes(org.id, source.id, raw_bytes)
    dataset = MonitoredDataset(
        organization_id=org.id,
        data_source_id=source.id,
        schema_name="csv",
        table_name="orders_daily",
        display_name="Daily Orders",
        file_path=stored_path,
    )
    db.add(dataset)
    db.flush()
    db.add(
        SchemaVersion(
            organization_id=org.id,
            dataset_id=dataset.id,
            version_number=1,
            columns_snapshot=cols_schema,
        )
    )
    db.commit()

    # Add deterministic rules
    create_quality_rule(
        db,
        org.id,
        QualityRuleCreate(
            dataset_id=dataset.id,
            name="Customer Email Null % < 5%",
            column_name="customer_email",
            rule_type="null_pct_max",
            config={"max_null_pct": 5.0},
            severity=RuleSeverity.HIGH,
        ),
    )
    create_quality_rule(
        db,
        org.id,
        QualityRuleCreate(
            dataset_id=dataset.id,
            name="Minimum Daily Orders Volume",
            rule_type="row_count_min",
            config={"min_rows": 100},
            severity=RuleSeverity.CRITICAL,
        ),
    )

    # Establish 7 normal baseline runs
    for _ in range(7):
        execute_dataset_monitoring_pipeline(db, org.id, dataset.id)

    # Inject a degraded CSV (row drop + 35% null emails)
    degraded_bytes = generate_orders_csv(rows=25, null_rate=0.35, seed=99)
    dataset.file_path = save_csv_bytes(org.id, source.id, degraded_bytes)
    db.commit()
    execute_dataset_monitoring_pipeline(db, org.id, dataset.id)

    # Run AI investigation on generated incidents
    incidents = list(db.scalars(select(Incident).where(Incident.organization_id == org.id)).all())
    for inc in incidents:
        run_incident_investigation(db, org.id, inc.id, provider=MockAIProvider())

    return {
        "status": "seeded",
        "organization_id": str(org.id),
        "dataset_id": str(dataset.id),
        "incidents_created": len(incidents),
    }


if __name__ == "__main__":
    import asyncio

    os.environ.setdefault("DATABASE_URL", "sqlite:///./signalwatch_demo.db")
    with SessionLocal() as session:
        result = asyncio.run(seed_demo_environment(session))
        print(result)
