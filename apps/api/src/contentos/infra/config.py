"""Validated environment configuration for ContentOS."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    SERVICE_NAME: str = "contentos-api"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    API_DEBUG: bool = False

    # Required connection strings (masked via SecretStr)
    DATABASE_URL: SecretStr
    DATABASE_MIGRATION_URL: SecretStr | None = None
    REDIS_URL: SecretStr
    CELERY_BROKER_URL: SecretStr | None = None
    CELERY_RESULT_BACKEND: SecretStr | None = None

    DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DB_MAX_OVERFLOW: int = Field(default=5, ge=0, le=50)
    DB_ECHO: bool = False

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    @field_validator("DATABASE_URL", "REDIS_URL")
    @classmethod
    def validate_non_empty_secret_url(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if not raw:
            raise ValueError("Connection URL must not be empty.")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def effective_broker_url(self) -> str:
        if self.CELERY_BROKER_URL is not None:
            return self.CELERY_BROKER_URL.get_secret_value()
        return self.REDIS_URL.get_secret_value()

    @property
    def effective_result_backend(self) -> str:
        if self.CELERY_RESULT_BACKEND is not None:
            return self.CELERY_RESULT_BACKEND.get_secret_value()
        return self.REDIS_URL.get_secret_value()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated Settings instance."""
    return Settings()
