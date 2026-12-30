from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "SignalWatch"
    API_V1_PREFIX: str = "/api/v1"

    SECRET_KEY: str = "dev-insecure-secret-key-change-in-production-32bytes"
    CREDENTIALS_ENCRYPTION_KEY: str = ""
    FRONTEND_ORIGIN: str = "http://localhost:3000"

    DATABASE_URL: str = "postgresql+psycopg://signalwatch:signalwatch@localhost:5432/signalwatch"
    REDIS_URL: str = "redis://localhost:6379/0"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ALGORITHM: str = "HS256"

    ALLOW_PRIVATE_NETWORK_SOURCES: bool = True
    UPLOAD_DIR: str = "uploads"
    MAX_CSV_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 MB
    EXTERNAL_DB_TIMEOUT_MS: int = 15_000

    AI_PROVIDER: str = "mock"
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    AI_TIMEOUT_SECONDS: float = 30.0


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
