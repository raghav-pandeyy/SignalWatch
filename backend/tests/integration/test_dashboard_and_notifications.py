import io
from pathlib import Path
from uuid import UUID

import fakeredis
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.workers.tasks import execute_dataset_monitoring_pipeline


def _register_and_upload(client: TestClient, email: str, org: str) -> tuple[dict, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Dash User",
            "organization_name": org,
        },
    )
    assert reg.status_code == 201
    tokens = reg.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    up = client.post(
        "/api/v1/sources/csv",
        data={"name": "Orders"},
        files={"file": ("orders.csv", io.BytesIO(b"id,amount\n1,10\n"), "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201
    return tokens, up.json()["dataset"]["id"]


def test_dashboard_analytics_and_notification_deduplication(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        tokens, ds_id = _register_and_upload(client, "dash_a@acme.io", "Acme Dash")
        other_tokens, _ = _register_and_upload(client, "dash_b@beta.io", "Beta Dash")
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other_tokens['access_token']}"}
        org_id = tokens["user"]["memberships"][0]["organization_id"]

        client.post(
            "/api/v1/rules",
            json={
                "dataset_id": ds_id,
                "name": "Critical Min Rows",
                "rule_type": "row_count_min",
                "config": {"min_rows": 500},
                "severity": "CRITICAL",
            },
            headers=headers,
        )

        fake_redis = fakeredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr("app.workers.tasks.get_redis_client", lambda: fake_redis)

        # Run twice -> 1st creates incident + 1 notification, 2nd deduplicates (still 1 notification)
        execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))
        execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))

        notifs = client.get("/api/v1/notifications?unread_only=true", headers=headers).json()
        assert len(notifs) == 1
        notif_id = notifs[0]["id"]

        # Mark read & verify unread_only becomes empty
        assert client.patch(f"/api/v1/notifications/{notif_id}/read", headers=headers).status_code == 200
        assert client.get("/api/v1/notifications?unread_only=true", headers=headers).json() == []

        # Dashboard summary reflects real DB state
        summary = client.get("/api/v1/dashboard/summary", headers=headers).json()
        assert summary["total_datasets"] == 1
        assert summary["critical_datasets"] == 1
        assert summary["open_incidents"] == 1
        assert summary["critical_incidents"] == 1
        assert 0.0 <= summary["overall_quality_score"] < 100.0

        # Dashboard trends
        trends = client.get(f"/api/v1/dashboard/trends?days=7&dataset_id={ds_id}", headers=headers).json()
        assert len(trends["check_history"]) == 1
        assert trends["check_history"][0]["failed"] == 2

        # Cross-org isolation: Org B does not see Org A's incident or notification
        summary_b = client.get("/api/v1/dashboard/summary", headers=other_headers).json()
        assert summary_b["open_incidents"] == 0
        assert client.patch(f"/api/v1/notifications/{notif_id}/read", headers=other_headers).status_code == 404
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()
