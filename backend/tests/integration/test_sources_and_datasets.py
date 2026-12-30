import io
from pathlib import Path
from unittest.mock import MagicMock

import psycopg
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.sources.models import DataSource


def _register_user(client: TestClient, email: str, org_name: str) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": email.split("@")[0].title(),
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_postgres_source_registration_encryption_and_discovery(
    client: TestClient, db_session: Session, monkeypatch
):
    admin = _register_user(client, "pgadmin@acme.io", "Acme PG")
    headers = {"Authorization": f"Bearer {admin['access_token']}"}

    # Register PG source
    create_res = client.post(
        "/api/v1/sources/postgres",
        json={
            "name": "Prod Analytics Replica",
            "host": "pg-replica.internal",
            "port": 5432,
            "database": "analytics",
            "username": "readonly_user",
            "password": "TopSecretDbPassword!",
            "sslmode": "require",
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["name"] == "Prod Analytics Replica"
    assert "password" not in body
    assert "encrypted_credentials" not in body

    # Verify DB stores encrypted password, not plaintext
    stored = db_session.scalar(select(DataSource).where(DataSource.name == "Prod Analytics Replica"))
    assert stored is not None
    assert stored.encrypted_credentials is not None
    assert "TopSecretDbPassword!" not in stored.encrypted_credentials

    # Mock psycopg for connection test and discovery
    mock_cursor = MagicMock()
    mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
    mock_cursor.__exit__ = MagicMock(return_value=False)
    mock_cursor.fetchone.return_value = (1,)
    mock_cursor.fetchall.return_value = [
        ("public", "orders", "id", "integer", "NO"),
        ("public", "orders", "amount", "numeric", "YES"),
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor
    monkeypatch.setattr(psycopg, "connect", lambda **kwargs: mock_conn)

    test_res = client.post(f"/api/v1/sources/{body['id']}/test", headers=headers)
    assert test_res.status_code == 200
    assert test_res.json()["ok"] is True

    disc_res = client.post(f"/api/v1/sources/{body['id']}/discover", headers=headers)
    assert disc_res.status_code == 200
    tables = disc_res.json()
    assert len(tables) == 1
    assert tables[0]["table_name"] == "orders"
    assert len(tables[0]["columns"]) == 2

    # Select dataset for monitoring
    ds_res = client.post(
        "/api/v1/datasets",
        json={
            "data_source_id": body["id"],
            "schema_name": "public",
            "table_name": "orders",
            "display_name": "Orders Table",
        },
        headers=headers,
    )
    assert ds_res.status_code == 201
    ds_id = ds_res.json()["id"]

    schema_res = client.get(f"/api/v1/datasets/{ds_id}/schema", headers=headers)
    assert schema_res.status_code == 200
    assert schema_res.json()["version_number"] == 1
    assert len(schema_res.json()["columns_snapshot"]) == 2


def test_csv_upload_schema_inference_reupload_and_validation(
    client: TestClient, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("MAX_CSV_UPLOAD_BYTES", "2048")
    get_settings.cache_clear()

    try:
        user = _register_user(client, "csv@acme.io", "CSV Org")
        headers = {"Authorization": f"Bearer {user['access_token']}"}

        csv_content = (
            b"order_id,amount,is_paid,created_at,country\n"
            b"1,19.99,true,2026-12-01,US\n"
            b"2,42.50,false,2026-12-02,\n"
        )

        up_res = client.post(
            "/api/v1/sources/csv",
            data={"name": "Daily Orders CSV"},
            files={"file": ("orders.csv", io.BytesIO(csv_content), "text/csv")},
            headers=headers,
        )
        assert up_res.status_code == 201
        source_id = up_res.json()["source"]["id"]
        dataset_id = up_res.json()["dataset"]["id"]

        schema_v1 = client.get(f"/api/v1/datasets/{dataset_id}/schema", headers=headers).json()
        cols = {c["name"]: c for c in schema_v1["columns_snapshot"]}
        assert cols["order_id"]["data_type"] == "integer"
        assert cols["amount"]["data_type"] == "float"
        assert cols["is_paid"]["data_type"] == "boolean"
        assert cols["created_at"]["data_type"] == "datetime"
        assert cols["country"]["is_nullable"] is True

        # Re-upload new version
        csv_v2 = b"order_id,amount,country\n1,19.99,US\n"
        re_res = client.post(
            f"/api/v1/sources/{source_id}/csv/upload",
            files={"file": ("orders_v2.csv", io.BytesIO(csv_v2), "text/csv")},
            headers=headers,
        )
        assert re_res.status_code == 200
        history = client.get(f"/api/v1/datasets/{dataset_id}/schema/history", headers=headers).json()
        assert len(history) == 2
        assert history[0]["version_number"] == 2

        # Reject non-CSV extension
        bad_ext = client.post(
            "/api/v1/sources/csv",
            data={"name": "Bad Ext"},
            files={"file": ("malware.exe", io.BytesIO(b"abc"), "application/octet-stream")},
            headers=headers,
        )
        assert bad_ext.status_code == 400

        # Reject oversized CSV (> 2048 bytes)
        oversized = b"a,b\n" + (b"1,2\n" * 600)
        big_res = client.post(
            "/api/v1/sources/csv",
            data={"name": "Too Big"},
            files={"file": ("big.csv", io.BytesIO(oversized), "text/csv")},
            headers=headers,
        )
        assert big_res.status_code == 413
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        monkeypatch.delenv("MAX_CSV_UPLOAD_BYTES", raising=False)
        get_settings.cache_clear()


def test_source_and_dataset_rbac_and_org_isolation(client: TestClient):
    org_a = _register_user(client, "admin_a@a.io", "Org A")
    org_b = _register_user(client, "admin_b@b.io", "Org B")
    viewer_user = _register_user(client, "viewer@v.io", "Viewer Org")

    org_a_id = org_a["user"]["memberships"][0]["organization_id"]
    headers_a = {"Authorization": f"Bearer {org_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['access_token']}"}

    # Add viewer_user to Org A as VIEWER
    client.post(
        "/api/v1/organizations/members",
        json={"email": "viewer@v.io", "role": "VIEWER"},
        headers=headers_a,
    )
    viewer_headers_a = {
        "Authorization": f"Bearer {viewer_user['access_token']}",
        "X-Organization-ID": org_a_id,
    }

    # VIEWER cannot create a PG source
    forbidden_res = client.post(
        "/api/v1/sources/postgres",
        json={
            "name": "Unauthorized PG",
            "host": "db.test",
            "port": 5432,
            "database": "db",
            "username": "u",
            "password": "p",
        },
        headers=viewer_headers_a,
    )
    assert forbidden_res.status_code == 403

    # Admin A creates a PG source
    src_res = client.post(
        "/api/v1/sources/postgres",
        json={
            "name": "Org A PG",
            "host": "db.test",
            "port": 5432,
            "database": "db",
            "username": "u",
            "password": "p",
        },
        headers=headers_a,
    )
    assert src_res.status_code == 201
    src_id = src_res.json()["id"]

    # Org B cannot access or delete Org A's source
    assert client.get(f"/api/v1/sources/{src_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/sources/{src_id}", headers=headers_b).status_code == 404
