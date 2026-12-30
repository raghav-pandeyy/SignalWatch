import io
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings


def _register(client: TestClient, email: str, org: str) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Profiler User",
            "organization_name": org,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_profiling_persistence_comparison_and_isolation(
    client: TestClient, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        org_a = _register(client, "prof_a@acme.io", "Acme Prof")
        org_b = _register(client, "prof_b@beta.io", "Beta Prof")
        headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

        # Upload CSV v1 (4 rows, 0 nulls)
        csv_v1 = b"id,amount\n1,10\n2,20\n3,30\n4,40\n"
        up = client.post(
            "/api/v1/sources/csv",
            data={"name": "Orders"},
            files={"file": ("orders.csv", io.BytesIO(csv_v1), "text/csv")},
            headers=headers_a,
        )
        assert up.status_code == 201
        source_id = up.json()["source"]["id"]
        dataset_id = up.json()["dataset"]["id"]

        run1_res = client.post(f"/api/v1/datasets/{dataset_id}/profile", headers=headers_a)
        assert run1_res.status_code == 201
        run1 = run1_res.json()
        assert run1["status"] == "COMPLETED"
        assert run1["row_count"] == 4
        assert len(run1["column_profiles"]) == 2

        # Upload CSV v2 (2 rows, 50% null amount) and profile again
        csv_v2 = b"id,amount\n1,\n2,50\n"
        reup = client.post(
            f"/api/v1/sources/{source_id}/csv/upload",
            files={"file": ("orders_v2.csv", io.BytesIO(csv_v2), "text/csv")},
            headers=headers_a,
        )
        assert reup.status_code == 200

        run2_res = client.post(f"/api/v1/datasets/{dataset_id}/profile", headers=headers_a)
        assert run2_res.status_code == 201
        run2 = run2_res.json()
        assert run2["row_count"] == 2

        # Compare runs
        cmp_res = client.get(
            f"/api/v1/datasets/{dataset_id}/profiles/compare?run_a={run1['id']}&run_b={run2['id']}",
            headers=headers_a,
        )
        assert cmp_res.status_code == 200
        cmp = cmp_res.json()
        assert cmp["row_count_delta"] == -2
        amt_cmp = next(c for c in cmp["columns"] if c["column_name"] == "amount")
        assert amt_cmp["null_pct_delta"] == 50.0

        # List & get single profile
        list_res = client.get(f"/api/v1/datasets/{dataset_id}/profiles", headers=headers_a)
        assert list_res.status_code == 200
        assert len(list_res.json()) == 2

        # Cross-org isolation
        assert client.get(f"/api/v1/datasets/{dataset_id}/profiles", headers=headers_b).status_code == 404
        assert (
            client.get(
                f"/api/v1/datasets/{dataset_id}/profiles/{run1['id']}", headers=headers_b
            ).status_code
            == 404
        )
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()
