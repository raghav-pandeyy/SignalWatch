import logging
from datetime import timedelta

import jwt
import pytest

from app.core.logging import StructuredJsonFormatter, redact_dict
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hashing_and_verification():
    raw = "StrongPass!2026"
    hashed_1 = hash_password(raw)
    hashed_2 = hash_password(raw)

    assert hashed_1 != raw
    assert hashed_1 != hashed_2  # unique per-password salt
    assert verify_password(raw, hashed_1) is True
    assert verify_password("WrongPass!2026", hashed_1) is False


def test_jwt_access_and_refresh_tokens():
    access = create_access_token("user-123")
    refresh = create_refresh_token("user-123")

    decoded_access = decode_token(access)
    decoded_refresh = decode_token(refresh)

    assert decoded_access["sub"] == "user-123"
    assert decoded_access["type"] == "access"
    assert decoded_refresh["sub"] == "user-123"
    assert decoded_refresh["type"] == "refresh"


def test_expired_token_rejected():
    expired = create_access_token("user-123", expires_delta=timedelta(seconds=-5))
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(expired)


def test_log_redaction_strips_secrets():
    cleaned = redact_dict(
        {
            "user_id": "abc",
            "password": "secret-value",
            "nested": {"access_token": "tok-123", "ok": "visible"},
        }
    )
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["access_token"] == "[REDACTED]"
    assert cleaned["nested"]["ok"] == "visible"

    formatter = StructuredJsonFormatter()
    record = logging.LogRecord("test", logging.INFO, "", 0, "connecting to postgresql+psycopg://user:s3cr3t@host/db", (), None)
    formatted = formatter.format(record)
    assert "s3cr3t" not in formatted
    assert "[REDACTED]" in formatted
