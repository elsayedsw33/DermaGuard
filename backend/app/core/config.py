"""Validated application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration; secrets and deployment values come from the environment."""

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "DermaGuard API"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    database_url: str = "postgresql+asyncpg://clinic:clinic@localhost:5432/dermaguard"
    models_dir: Path = Path("..")
    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "dermaguard-private"
    s3_access_key: str = "minioadmin"
    s3_secret_key: SecretStr = SecretStr("minioadmin")
    s3_region: str = "us-east-1"
    signed_url_seconds: int = Field(default=60, ge=1, le=60)
    cors_origins: str = "http://localhost:5173"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    secret_key: str = "development-only-change-this-secret"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    demo_org_name: str = "DermaGuard Demo Clinic"
    demo_org_slug: str = "demo-clinic"
    demo_clinician_email: str = "clinician@demo.dermaguard.local"
    demo_clinician_password: str = ""
    demo_staff_email: str = "staff@demo.dermaguard.local"
    demo_staff_password: str = ""
    auth_ip_limit: int = 20
    auth_ip_window_minutes: int = 15
    secure_cookies: bool | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "Settings":
        """Reject unsafe auth configuration outside local development and tests."""

        if self.access_token_minutes < 1 or self.refresh_token_days < 1:
            raise ValueError("Token lifetimes must be positive.")
        if self.auth_ip_limit < 1 or self.auth_ip_window_minutes < 1:
            raise ValueError("Auth rate limits must be positive.")
        if self.app_env in {"staging", "production"}:
            if (
                len(self.secret_key) < 32
                or self.secret_key == "development-only-change-this-secret"
            ):
                raise ValueError("SECRET_KEY must be a unique value of at least 32 characters.")
            if self.secure_cookies is False:
                raise ValueError(
                    "Secure auth cookies cannot be disabled outside local development."
                )
            if self.s3_secret_key.get_secret_value() == "minioadmin":
                raise ValueError("S3_SECRET_KEY must be unique outside local development.")
            if not self.s3_endpoint.startswith("https://"):
                raise ValueError("S3_ENDPOINT must use HTTPS outside local development.")
        return self

    @property
    def auth_cookies_secure(self) -> bool:
        """Use secure cookies by default outside local development and tests."""

        return (
            self.secure_cookies
            if self.secure_cookies is not None
            else self.app_env not in {"development", "test"}
        )

    @property
    def cors_origin_list(self) -> list[str]:
        """Return configured CORS origins as a trimmed list."""

        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return process-wide settings, validating configuration on first use."""

    return Settings()
