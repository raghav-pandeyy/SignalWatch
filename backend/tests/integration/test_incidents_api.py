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
            "full_name": "Incident User",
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


def test_incident_creation_deduplication_lifecycle_and_isolation(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        tokens, ds_id = _register_and_upload(client, "inc_a@acme.io", "Acme Inc")
        other_tokens, _ = _register_and_upload(client, "inc_b@beta.io", "Beta Inc")
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other_tokens['access_token']}"}
        org_id = tokens["user"]["memberships"][0]["organization_id"]
        user_id = tokens["user"]["id"]

        # Create failing rule (min_rows=100, dataset has 1 row)
        client.post(
            "/api/v1/rules",
            json={
                "dataset_id": ds_id,
                "name": "Min 100 Rows",
                "rule_type": "row_count_min",
                "config": {"min_rows": 100},
                "severity": "CRITICAL",
            },
            headers=headers,
        )

        fake_redis = fakeredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr("app.workers.tasks.get_redis_client", lambda: fake_redis)

        # Run monitoring twice -> should deduplicate into ONE incident with occurrence_count=2
        execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))
        execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))

        inc_list = client.get("/api/v1/incidents?severity=CRITICAL", headers=headers).json()
        assert len(inc_list) == 1
        inc_id = inc_list[0]["id"]
        assert inc_list[0]["occurrence_count"] == 2
        assert inc_list[0]["status"] == "OPEN"

        # Assign & comment
        assign_res = client.post(
            f"/api/v1/incidents/{inc_id}/assign",
            json={"assigned_to_user_id": user_id},
            headers=headers,
        )
        assert assign_res.status_code == 201

        cmt_res = client.post(
            f"/api/v1/incidents/{inc_id}/comments",
            json={"body": "Checking upstream ETL job."},
            headers=headers,
        )
        assert cmt_res.status_code == 201

        # Valid transitions: OPEN -> INVESTIGATING -> RESOLVED
        assert (
            client.patch(
                f"/api/v1/incidents/{inc_id}/status",
                json={"status": "INVESTIGATING"},
                headers=headers,
            ).status_code
            == 200
        )
        res_ok = client.patch(
            f"/api/v1/incidents/{inc_id}/status",
            json={"status": "RESOLVED", "resolution_notes": "Backfilled missing rows."},
            headers=headers,
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["resolved_at"] is not None

        # Invalid transition: RESOLVED -> INVESTIGATING (must reopen to OPEN first)
        bad_trans = client.patch(
            f"/api/v1/incidents/{inc_id}/status",
            json={"status": "INVESTIGATING"},
            headers=headers,
        )
        assert bad_trans.status_code == 400

        # Cross-org isolation
        assert client.get(f"/api/v1/incidents/{inc_id}", headers=other_headers).status_code == 404
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()
