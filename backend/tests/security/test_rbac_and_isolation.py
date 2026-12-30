from fastapi.testclient import TestClient


def _register(client: TestClient, email: str, org_name: str) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePassword123!",
            "full_name": email.split("@")[0].title(),
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_rbac_enforcement_for_organization_members(client: TestClient):
    admin_data = _register(client, "admin@org1.io", "Org One")
    viewer_data = _register(client, "viewer@org2.io", "Org Two")
    engineer_data = _register(client, "eng@org3.io", "Org Three")

    org1_id = admin_data["user"]["memberships"][0]["organization_id"]
    admin_headers = {
        "Authorization": f"Bearer {admin_data['access_token']}",
        "X-Organization-ID": org1_id,
    }

    # Admin adds viewer_data as VIEWER and engineer_data as DATA_ENGINEER to Org One
    add_v = client.post(
        "/api/v1/organizations/members",
        json={"email": "viewer@org2.io", "role": "VIEWER"},
        headers=admin_headers,
    )
    assert add_v.status_code == 201

    add_e = client.post(
        "/api/v1/organizations/members",
        json={"email": "eng@org3.io", "role": "DATA_ENGINEER"},
        headers=admin_headers,
    )
    assert add_e.status_code == 201

    # VIEWER can read current org, but CANNOT list or add members
    viewer_headers = {
        "Authorization": f"Bearer {viewer_data['access_token']}",
        "X-Organization-ID": org1_id,
    }
    assert client.get("/api/v1/organizations/current", headers=viewer_headers).status_code == 200
    assert client.get("/api/v1/organizations/members", headers=viewer_headers).status_code == 403
    assert (
        client.post(
            "/api/v1/organizations/members",
            json={"email": "someone@x.io", "role": "VIEWER"},
            headers=viewer_headers,
        ).status_code
        == 403
    )

    # DATA_ENGINEER also cannot manage org members (ADMIN only)
    eng_headers = {
        "Authorization": f"Bearer {engineer_data['access_token']}",
        "X-Organization-ID": org1_id,
    }
    assert client.get("/api/v1/organizations/members", headers=eng_headers).status_code == 403

    # ADMIN can list and update roles
    members_res = client.get("/api/v1/organizations/members", headers=admin_headers)
    assert members_res.status_code == 200
    assert len(members_res.json()) == 3

    viewer_id = viewer_data["user"]["id"]
    upd_res = client.patch(
        f"/api/v1/organizations/members/{viewer_id}",
        json={"role": "DATA_ENGINEER"},
        headers=admin_headers,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["role"] == "DATA_ENGINEER"


def test_cross_organization_isolation(client: TestClient):
    org1_user = _register(client, "user1@alpha.io", "Alpha Corp")
    org2_user = _register(client, "user2@beta.io", "Beta Corp")

    org2_id = org2_user["user"]["memberships"][0]["organization_id"]

    # User 1 attempts to access Org 2 via X-Organization-ID header
    res = client.get(
        "/api/v1/organizations/current",
        headers={
            "Authorization": f"Bearer {org1_user['access_token']}",
            "X-Organization-ID": org2_id,
        },
    )
    assert res.status_code == 403

    # Unauthenticated access is rejected
    assert client.get("/api/v1/organizations/current").status_code == 401
