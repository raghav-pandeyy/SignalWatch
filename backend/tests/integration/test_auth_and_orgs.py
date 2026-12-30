import os
import tempfile

from alembic.config import Config
from fastapi.testclient import TestClient

from alembic import command


def test_health_endpoint(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["services"] == {"database": "up", "redis": "up"}
    assert "X-Correlation-ID" in res.headers


def test_register_success_and_duplicate_failure(client: TestClient):
    payload = {
        "email": "alice@signalwatch.io",
        "password": "StrongPassword123!",
        "full_name": "Alice Engineer",
        "organization_name": "Acme Data",
    }
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["user"]["email"] == "alice@signalwatch.io"
    assert len(data["user"]["memberships"]) == 1
    assert data["user"]["memberships"][0]["role"] == "ADMIN"

    # Duplicate email returns 409
    dup = client.post("/api/v1/auth/register", json=payload)
    assert dup.status_code == 409


def test_register_validation_failure(client: TestClient):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "not-an-email",
            "password": "short",
            "full_name": "A",
            "organization_name": "X",
        },
    )
    assert res.status_code == 422


def test_login_refresh_me_and_logout(client: TestClient):
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@signalwatch.io",
            "password": "BobPassword123!",
            "full_name": "Bob Admin",
            "organization_name": "Bob Org",
        },
    )

    # Wrong password
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@signalwatch.io", "password": "WrongPassword!"},
    )
    assert bad.status_code == 401

    # Valid login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@signalwatch.io", "password": "BobPassword123!"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()

    # /auth/me
    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "bob@signalwatch.io"

    # Refresh token rotation
    ref_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert ref_res.status_code == 200
    new_tokens = ref_res.json()

    # Old refresh token is revoked after rotation
    reused = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert reused.status_code == 401

    # Logout revokes new refresh token
    logout_res = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert logout_res.status_code == 204

    after_logout = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert after_logout.status_code == 401


def test_alembic_upgrade_and_downgrade_roundtrip():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        cfg = Config("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)
