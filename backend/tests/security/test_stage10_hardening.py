import sys
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import check_rate_limit


def test_security_headers_and_rate_limiting(client: TestClient, monkeypatch):
    fake_redis = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("app.core.rate_limit.get_redis_client", lambda: fake_redis)

    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    # Rate limit check: 3 allowed, 4th blocked
    assert check_rate_limit("10.0.0.1", "auth", limit=3) is True
    assert check_rate_limit("10.0.0.1", "auth", limit=3) is True
    assert check_rate_limit("10.0.0.1", "auth", limit=3) is True
    assert check_rate_limit("10.0.0.1", "auth", limit=3) is False


@pytest.mark.anyio
async def test_demo_seed_generator_end_to_end(db_session: Session, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    fake_redis = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("app.workers.tasks.get_redis_client", lambda: fake_redis)

    scripts_dir = Path(__file__).resolve().parents[3] / "scripts" / "seed_and_eval"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))

    from seed_demo import seed_demo_environment

    try:
        result = await seed_demo_environment(db_session)
        assert result["status"] == "seeded"
        assert result["incidents_created"] >= 1

        # Idempotent re-run
        second = await seed_demo_environment(db_session)
        assert second["status"] == "already_seeded"
    finally:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
        get_settings.cache_clear()
