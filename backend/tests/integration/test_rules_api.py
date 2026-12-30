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
            "full_name": "Rule User",
            "organization_name": org,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_rules_crud_execution_disabled_and_org_isolation(
    client: TestClient, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        org_a = _register(client, "rule_a@acme.io", "Acme Rules")
        org_b = _register(client, "rule_b@beta.io", "Beta Rules")
        headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
        headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

        csv_bytes = b"id,amount\n1,10\n2,\n3,30\n"
        up = client.post(
            "/api/v1/sources/csv",
            data={"name": "Orders"},
            files={"file": ("orders.csv", io.BytesIO(csv_bytes), "text/csv")},
            headers=headers_a,
        )
        assert up.status_code == 201
        dataset_id = up.json()["dataset"]["id"]

        # Invalid config rejected
        bad_rule = client.post(
            "/api/v1/rules",
            json={
                "dataset_id": dataset_id,
                "name": "Bad Rule",
                "column_name": "amount",
                "rule_type": "null_pct_max",
                "config": {"max_null_pct": 200},
            },
            headers=headers_a,
        )
        assert bad_rule.status_code == 400

        # Create valid rule (max 10% nulls, actual will be 33.33% -> FAIL)
        create_res = client.post(
            "/api/v1/rules",
            json={
                "dataset_id": dataset_id,
                "name": "Amount Null Check",
                "column_name": "amount",
                "rule_type": "null_pct_max",
                "config": {"max_null_pct": 10.0},
                "severity": "HIGH",
            },
            headers=headers_a,
        )
        assert create_res.status_code == 201
        rule_id = create_res.json()["id"]

        # Execute rule
        exec_res = client.post(f"/api/v1/rules/{rule_id}/execute", headers=headers_a)
        assert exec_res.status_code == 201
        assert exec_res.json()["status"] == "FAIL"

        # Update threshold to 50% -> PASS
        client.patch(
            f"/api/v1/rules/{rule_id}",
            json={"config": {"max_null_pct": 50.0}},
            headers=headers_a,
        )
        exec_pass = client.post(f"/api/v1/rules/{rule_id}/execute", headers=headers_a)
        assert exec_pass.status_code == 201
        assert exec_pass.json()["status"] == "PASS"

        # History contains 2 runs
        runs_res = client.get(f"/api/v1/rules/{rule_id}/runs", headers=headers_a)
        assert runs_res.status_code == 200
        assert len(runs_res.json()) == 2

        # Disable rule -> cannot execute
        client.patch(f"/api/v1/rules/{rule_id}", json={"is_enabled": False}, headers=headers_a)
        disabled_exec = client.post(f"/api/v1/rules/{rule_id}/execute", headers=headers_a)
        assert disabled_exec.status_code == 400

        # Cross-org isolation
        assert client.get(f"/api/v1/rules/{rule_id}", headers=headers_b).status_code == 404
        assert client.post(f"/api/v1/rules/{rule_id}/execute", headers=headers_b).status_code == 404
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()
