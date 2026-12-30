import contextvars
import json
import logging
import re
from datetime import UTC, datetime

correlation_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("correlation_id", default="-")

SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "secret",
    "secret_key",
    "token",
    "access_token",
    "refresh_token",
    "encrypted_credentials",
    "dsn",
    "authorization",
}


def redact_dict(data: dict) -> dict:
    """Recursively redact sensitive keys from log metadata."""
    cleaned: dict = {}
    for k, v in data.items():
        if k.lower() in SENSITIVE_KEYS:
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = redact_dict(v)
        else:
            cleaned[k] = v
    return cleaned


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with correlation IDs and secret redaction."""

    _dsn_pattern = re.compile(r"(postgres(?:ql)?(?:\+\w+)?://[^:]+:)([^@]+)(@)")

    def format(self, record: logging.LogRecord) -> str:
        msg = self._dsn_pattern.sub(r"\1[REDACTED]\3", record.getMessage())
        payload: dict = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": correlation_id_ctx.get(),
            "message": msg,
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(redact_dict(extra))
        return json.dumps(payload, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root logger with structured JSON output."""
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
