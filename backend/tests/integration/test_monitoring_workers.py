import io
from pathlib import Path
from unittest.mock import MagicMock

import fakeredis
import pytest
from celery.exceptions import SoftTimeLimitExceeded
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.profiling.models import ProfilingRun
from app.modules.rules.models import QualityCheckRun
from app.workers.models import JobStatus, ScheduledJob
from app.workers.tasks import (
    dispatch_due_datasets,
    execute_dataset_monitoring_pipeline,
    run_dataset_monitoring,
)


def _register_and_upload(client: TestClient, email: str, org: str) -> tuple[dict, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Worker User",
            "organization_name": org,
        },
    )
    assert reg.status_code == 201
    tokens = reg.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    up = client.post(
        "/api/v1/sources/csv",
        data={"name": "Orders"},
        files={"file": ("orders.csv", io.BytesIO(b"id,amount\n1,10\n2,20\n"), "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201
    return tokens, up.json()["dataset"]["id"]


def test_monitoring_pipeline_success_and_duplicate_lock(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        tokens, ds_id = _register_and_upload(client, "worker@acme.io", "Acme Worker")
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        org_id = tokens["user"]["memberships"][0]["organization_id"]

        # Create a rule
        client.post(
            "/api/v1/rules",
            json={
                "dataset_id": ds_id,
                "name": "Min Rows",
                "rule_type": "row_count_min",
                "config": {"min_rows": 2},
            },
            headers=headers,
        )

        fake_redis = fakeredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr("app.workers.tasks.get_redis_client", lambda: fake_redis)

        from uuid import UUID

        job = execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))
        assert job.status == JobStatus.COMPLETED.value
        assert job.finished_at is not None

        # Verify profiling and rule check ran
        assert len(db_session.scalars(select(ProfilingRun)).all()) >= 1
        assert len(db_session.scalars(select(QualityCheckRun)).all()) >= 1

        # Simulate concurrent duplicate lock held
        fake_redis.set(f"monitoring_lock:{ds_id}", "other-job", ex=300)
        dup_job = execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))
        assert dup_job.status == JobStatus.SKIPPED_DUPLICATE.value
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()


def test_monitoring_pipeline_failure_and_timeout_handling(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        tokens, ds_id = _register_and_upload(client, "fail@acme.io", "Fail Org")
        org_id = tokens["user"]["memberships"][0]["organization_id"]

        fake_redis = fakeredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr("app.workers.tasks.get_redis_client", lambda: fake_redis)
        monkeypatch.setattr(
            "app.workers.tasks.run_dataset_profiling",
            MagicMock(side_effect=RuntimeError("Simulated DB crash")),
        )

        from uuid import UUID

        with pytest.raises(RuntimeError, match="Simulated DB crash"):
            execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))

        failed = db_session.scalars(select(ScheduledJob)).all()[-1]
        assert failed.status == JobStatus.FAILED.value
        assert "Simulated DB crash" in (failed.error_message or "")

        # Timeout test in Celery task wrapper
        monkeypatch.setattr("app.workers.tasks.SessionLocal", lambda: db_session)
        monkeypatch.setattr(db_session, "close", lambda: None)
        monkeypatch.setattr(
            "app.workers.tasks.execute_dataset_monitoring_pipeline",
            MagicMock(side_effect=SoftTimeLimitExceeded()),
        )
        with pytest.raises(SoftTimeLimitExceeded):
            run_dataset_monitoring.apply(args=[org_id, ds_id, str(failed.id)]).get()
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()


def test_monitoring_api_and_beat_dispatch(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        tokens, ds_id = _register_and_upload(client, "api_mon@acme.io", "Mon Org")
        other = _register_and_upload(client, "other@beta.io", "Beta Mon")[0]
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other['access_token']}"}

        mock_delay = MagicMock()
        mock_delay.return_value = MagicMock(id="celery-task-123")
        monkeypatch.setattr("app.modules.monitoring.router.run_dataset_monitoring.delay", mock_delay)

        trigger_res = client.post(f"/api/v1/monitoring/datasets/{ds_id}/run", headers=headers)
        assert trigger_res.status_code == 202
        assert trigger_res.json()["celery_task_id"] == "celery-task-123"

        runs_res = client.get("/api/v1/monitoring/runs", headers=headers)
        assert runs_res.status_code == 200
        assert len(runs_res.json()) == 1

        # Cross-org isolation
        assert client.post(f"/api/v1/monitoring/datasets/{ds_id}/run", headers=other_headers).status_code == 404

        # Beat dispatch
        monkeypatch.setattr("app.workers.tasks.SessionLocal", lambda: db_session)
        monkeypatch.setattr(db_session, "close", lambda: None)
        monkeypatch.setattr("app.workers.tasks.run_dataset_monitoring.delay", mock_delay)
        count = dispatch_due_datasets()
        assert count >= 2
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()
