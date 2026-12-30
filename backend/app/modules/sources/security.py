import ipaddress
import re
import socket

from fastapi import HTTPException, status

from app.core.config import get_settings

_SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,62}$")


def validate_host_ssrf(host: str) -> None:
    """Reject loopback, link-local, and private RFC1918 targets unless explicitly allowed."""
    settings = get_settings()
    if settings.ALLOW_PRIVATE_NETWORK_SOURCES:
        return

    cleaned_host = host.strip()
    if not cleaned_host:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Host cannot be empty.")

    try:
        addr_infos = socket.getaddrinfo(cleaned_host, None)
    except socket.gaierror as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to resolve database host.",
        ) from exc

    for info in addr_infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Connections to private, loopback, or link-local addresses are blocked.",
            )


def validate_sql_identifier(identifier: str, kind: str = "identifier") -> str:
    """Validate that a schema, table, or column name contains only safe identifier characters."""
    if not _SAFE_IDENTIFIER_RE.match(identifier):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {kind} name: {identifier}",
        )
    return identifier


def quote_pg_identifier(identifier: str) -> str:
    """Safely double-quote a validated PostgreSQL identifier."""
    validate_sql_identifier(identifier)
    escaped = identifier.replace('"', '""')
    return f'"{escaped}"'
