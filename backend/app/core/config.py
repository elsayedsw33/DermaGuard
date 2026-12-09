"""Validated application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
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
    s3_signed_read_endpoint: str | None = None
    s3_bucket: str = "dermaguard-private"
    s3_access_key: str = "minioadmin"
    s3_secret_key: SecretStr = SecretStr("minioadmin")
    s3_region: str = "us-east-1"
    s3_addressing_style: Literal["auto", "virtual", "path"] = "auto"
    signed_url_seconds: int = Field(default=60, ge=1, le=60)
    cors_origins: str = "http://localhost:5173"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    secret_key: str = "development-only-change-this-secret"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    demo_org_name: str = "DermaGuard Demo Clinic"
    demo_org_slug: str = "demo-clinic"
    demo_prediction_profile: Literal["default", "disease_first"] = "default"
    demo_mri_enabled: bool = False
    demo_access_plan: Literal["free", "paid_demo"] = "free"
    demo_free_photo_limit: int = Field(default=3, ge=0)
    demo_clinician_email: str = "clinician@demo.dermaguard.local"
    demo_clinician_password: str = ""
    demo_staff_email: str = "staff@demo.dermaguard.local"
    demo_staff_password: str = ""
    demo_clinic_admin_email: str = "admin@demo.dermaguard.local"
    demo_clinic_admin_password: str = ""
    demo_second_clinician_email: str = "clinician2@demo.dermaguard.local"
    demo_second_clinician_password: str = ""
    auth_ip_limit: int = 20
    auth_ip_window_minutes: int = 15
    secure_cookies: bool | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("s3_signed_read_endpoint")
    @classmethod
    def validate_signed_read_endpoint(cls, value: str | None) -> str | None:
        if value is None:
            return None
        endpoint = urlsplit(value)
        if (
            endpoint.scheme != "https"
            or not endpoint.hostname
            or endpoint.username is not None
            or endpoint.path not in {"", "/"}
            or endpoint.query
            or endpoint.fragment
        ):
            raise ValueError("S3_SIGNED_READ_ENDPOINT must be an HTTPS origin.")
        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "Settings":
        """Reject unsafe auth configuration outside local development and tests."""

        if self.access_token_minutes < 1 or self.refresh_token_days < 1:
            raise ValueError("Token lifetimes must be positive.")
        if self.auth_ip_limit < 1 or self.auth_ip_window_minutes < 1:
            raise ValueError("Auth rate limits must be positive.")
        if self.app_env in {"staging", "production"}:
            if self.demo_access_plan != "free":
                raise ValueError("Paid demo access requires development or test.")
            if self.demo_prediction_profile != "default":
                raise ValueError("Demo prediction profiles require development or test.")
            if self.demo_mri_enabled:
                raise ValueError("The demo MRI module requires development or test.")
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
    def demo_models_enabled(self) -> bool:
        return self.demo_access_plan == "paid_demo"

    @property
    def demo_image_modules(self) -> tuple[str, ...]:
        return ("skin", "brain_mri") if self.demo_mri_enabled else ("skin",)

    @property
    def demo_photo_limit(self) -> int | None:
        return None if self.demo_models_enabled else self.demo_free_photo_limit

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
