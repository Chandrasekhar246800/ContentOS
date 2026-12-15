"""Validated environment configuration for ContentOS."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DEFAULT_JWT_KEY = "dev-only-insecure-jwt-signing-key-change-in-production-32chars"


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
    FRONTEND_BASE_URL: str = "http://localhost:3000"

    # Phase 2 Auth & Token Settings
    JWT_KEY_ID: str = "v1"
    JWT_SIGNING_KEY: SecretStr = SecretStr(_DEV_DEFAULT_JWT_KEY)
    JWT_ADDITIONAL_VERIFICATION_KEYS: SecretStr = SecretStr("")
    JWT_ISSUER: str = "contentos-api"
    JWT_AUDIENCE: str = "contentos-web"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=60)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, ge=1, le=90)
    EMAIL_VERIFICATION_EXPIRE_MINUTES: int = Field(default=60, ge=5, le=1440)
    PASSWORD_RESET_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=240)
    INVITATION_EXPIRE_DAYS: int = Field(default=7, ge=1, le=30)
    EMAIL_VERIFICATION_REQUIRED: bool = True
    COOKIE_SECURE: bool = False
    REFRESH_COOKIE_NAME: str = "contentos_refresh_token"
    REFRESH_COOKIE_PATH: str = "/api/v1/auth"

    # Rate Limiting
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=100)
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=300, ge=10, le=3600)
    AUTH_TOKEN_RATE_LIMIT_MAX: int = Field(default=10, ge=1, le=200)
    AUTH_TOKEN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=300, ge=10, le=3600)

    # Global Ollama-First AI Configuration (cloud providers disabled by default)
    CLOUD_AI_ENABLED: bool = False
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_REQUEST_TIMEOUT_SECONDS: float = Field(default=30.0, ge=1.0, le=300.0)
    OLLAMA_MAX_RETRIES: int = Field(default=1, ge=0, le=5)
    OLLAMA_GENERAL_MODEL: str = "qwen3-coder:latest"
    OLLAMA_FAST_MODEL: str = "qwen3-coder:latest"
    OLLAMA_ANALYSIS_MODEL: str = "qwen3-coder:latest"
    OLLAMA_GENERATION_MODEL: str = "qwen3-coder:latest"
    OLLAMA_VALIDATION_MODEL: str = "qwen3-coder:latest"
    OLLAMA_EMBEDDING_MODEL: str = "nomic-embed-text"
    OLLAMA_EMBEDDING_DIMENSIONS: int = Field(default=1536, ge=64, le=4096)

    @field_validator("DATABASE_URL", "REDIS_URL")
    @classmethod
    def validate_non_empty_secret_url(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if not raw:
            raise ValueError("Connection URL must not be empty.")
        return value

    @model_validator(mode="after")
    def validate_security_posture(self) -> "Settings":
        jwt_secret = self.JWT_SIGNING_KEY.get_secret_value().strip()
        if len(jwt_secret) < 32:
            raise ValueError("JWT_SIGNING_KEY must be at least 32 characters.")
        if self.APP_ENV in ("staging", "production") and jwt_secret == _DEV_DEFAULT_JWT_KEY:
            raise ValueError("Default development JWT_SIGNING_KEY cannot be used in staging/prod.")
        for origin in self.cors_origin_list:
            if origin == "*" or origin.lower() == "null":
                raise ValueError("Wildcard or 'null' origins are forbidden with credentialed CORS.")
        if self.APP_ENV == "production":
            if self.API_DEBUG:
                raise ValueError("API_DEBUG cannot be enabled in production.")
            object.__setattr__(self, "COOKIE_SECURE", True)
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def jwt_verification_keys(self) -> dict[str, str]:
        keys: dict[str, str] = {self.JWT_KEY_ID: self.JWT_SIGNING_KEY.get_secret_value()}
        extra_raw = self.JWT_ADDITIONAL_VERIFICATION_KEYS.get_secret_value().strip()
        if extra_raw:
            for pair in extra_raw.split(","):
                if ":" in pair:
                    kid, secret = pair.split(":", 1)
                    if kid.strip() and secret.strip():
                        keys[kid.strip()] = secret.strip()
        return keys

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
