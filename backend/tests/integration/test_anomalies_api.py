import io
from pathlib import Path
from uuid import UUID

import fakeredis
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.workers.tasks import execute_dataset_monitoring_pipeline


def _register_and_upload(client: TestClient, email: str, org: str, csv_bytes: bytes) -> tuple[dict, str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Anomaly User",
            "organization_name": org,
        },
    )
    assert reg.status_code == 201
    tokens = reg.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    up = client.post(
        "/api/v1/sources/csv",
        data={"name": "Metrics CSV"},
        files={"file": ("metrics.csv", io.BytesIO(csv_bytes), "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201
    return tokens, up.json()["source"]["id"], up.json()["dataset"]["id"]


def test_baseline_establishment_anomaly_detection_and_api(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        normal_csv = b"id,amount\n" + b"".join(f"{i},{100 + (i % 3)}\n".encode() for i in range(1, 21))
        tokens, src_id, ds_id = _register_and_upload(client, "anom@acme.io", "Acme Anom", normal_csv)
        other_tokens, _, _ = _register_and_upload(client, "other@beta.io", "Beta Anom", normal_csv)
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other_tokens['access_token']}"}
        org_id = tokens["user"]["memberships"][0]["organization_id"]

        fake_redis = fakeredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr("app.workers.tasks.get_redis_client", lambda: fake_redis)

        # Run 7 normal monitoring cycles to establish baseline
        for _ in range(7):
            execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))

        metrics_res = client.get(f"/api/v1/monitoring/datasets/{ds_id}/metrics", headers=headers)
        assert metrics_res.status_code == 200
        assert metrics_res.json()["baseline"]["established"] is True
        assert metrics_res.json()["baseline"]["count"] == 7

        # Re-upload anomalous CSV (only 2 rows instead of 20)
        dropped_csv = b"id,amount\n1,100\n2,101\n"
        client.post(
            f"/api/v1/sources/{src_id}/csv/upload",
            files={"file": ("metrics_drop.csv", io.BytesIO(dropped_csv), "text/csv")},
            headers=headers,
        )
        execute_dataset_monitoring_pipeline(db_session, UUID(org_id), UUID(ds_id))

        anom_res = client.get("/api/v1/anomalies", headers=headers)
        assert anom_res.status_code == 200
        anomalies = anom_res.json()
        assert len(anomalies) >= 1
        row_anom = next(a for a in anomalies if a["metric_name"] == "row_count")
        assert row_anom["observed_value"] == 2.0

        # Detail & cross-org isolation
        assert client.get(f"/api/v1/anomalies/{row_anom['id']}", headers=headers).status_code == 200
        assert client.get(f"/api/v1/anomalies/{row_anom['id']}", headers=other_headers).status_code == 404
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()
