from unittest.mock import MagicMock

import psycopg
import pytest
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.encryption import decrypt_secret, encrypt_secret
from app.modules.sources.postgres_connector import (
    open_readonly_pg_connection,
)
from app.modules.sources.postgres_connector import (
    test_postgres_connection as check_pg_connection,
)
from app.modules.sources.security import (
    quote_pg_identifier,
    validate_host_ssrf,
    validate_sql_identifier,
)


def test_credential_encryption_roundtrip():
    secret = "SuperSecretPgPass!99"
    cipher = encrypt_secret(secret)
    assert cipher != secret
    assert secret not in cipher
    assert decrypt_secret(cipher) == secret


def test_ssrf_blocks_private_and_loopback_when_disabled(monkeypatch):
    monkeypatch.setenv("ALLOW_PRIVATE_NETWORK_SOURCES", "false")
    get_settings.cache_clear()
    try:
        for bad_host in ["127.0.0.1", "169.254.169.254", "10.0.0.5", "192.168.1.10"]:
            with pytest.raises(HTTPException) as exc_info:
                validate_host_ssrf(bad_host)
            assert exc_info.value.status_code == 400
    finally:
        monkeypatch.setenv("ALLOW_PRIVATE_NETWORK_SOURCES", "true")
        get_settings.cache_clear()


def test_sql_identifier_validation_and_quoting():
    assert validate_sql_identifier("orders_2026") == "orders_2026"
    assert quote_pg_identifier("public") == '"public"'
    for bad in ["users; DROP TABLE users;--", "bad name", "123abc", 'col"name']:
        with pytest.raises(HTTPException):
            validate_sql_identifier(bad)


def test_readonly_pg_connection_sets_readonly_and_timeout(monkeypatch):
    executed_sql: list[str] = []
    mock_cursor = MagicMock()
    mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
    mock_cursor.__exit__ = MagicMock(return_value=False)
    mock_cursor.execute.side_effect = lambda sql: executed_sql.append(sql)
    mock_cursor.fetchone.return_value = (1,)

    mock_conn = MagicMock()
    mock_conn.cursor.return_value = mock_cursor

    monkeypatch.setattr(psycopg, "connect", lambda **kwargs: mock_conn)

    with open_readonly_pg_connection(
        {"host": "db.example.com", "port": 5432, "database": "analytics", "username": "ro_user"},
        "ro_pass",
    ) as conn:
        assert conn is mock_conn

    assert "SET TRANSACTION READ ONLY" in executed_sql
    assert any(s.startswith("SET LOCAL statement_timeout =") for s in executed_sql)
    mock_conn.rollback.assert_called_once()
    mock_conn.close.assert_called_once()


def test_postgres_connection_handles_invalid_creds_and_timeout(monkeypatch):
    def _raise_auth(**kwargs):
        raise psycopg.OperationalError("password authentication failed for user")

    monkeypatch.setattr(psycopg, "connect", _raise_auth)
    ok, msg, _ = check_pg_connection(
        {"host": "db.example.com", "port": 5432, "database": "db", "username": "u"}, "bad"
    )
    assert ok is False
    assert "authentication failed" in msg

    def _raise_timeout(**kwargs):
        raise psycopg.OperationalError("connection timeout expired")

    monkeypatch.setattr(psycopg, "connect", _raise_timeout)
    ok, msg, _ = check_pg_connection(
        {"host": "db.example.com", "port": 5432, "database": "db", "username": "u"}, "p"
    )
    assert ok is False
    assert "timeout" in msg
