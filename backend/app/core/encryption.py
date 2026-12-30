import base64
import hashlib

from cryptography.fernet import Fernet

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    """Build a Fernet instance from CREDENTIALS_ENCRYPTION_KEY or a deterministic dev key."""
    settings = get_settings()
    raw_key = settings.CREDENTIALS_ENCRYPTION_KEY.strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except ValueError:
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))

    if settings.APP_ENV == "production":
        raise RuntimeError("CREDENTIALS_ENCRYPTION_KEY must be set in production.")

    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive credential string for database storage."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored credential string."""
    return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
