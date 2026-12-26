from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Shopping Assistant"
    app_version: str = "0.1.0"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    openai_api_key: str | None = None
    openai_model: str | None = None
    openai_timeout_seconds: float = Field(default=30.0, gt=0)
    # Agent execution stays disabled until explicitly enabled by configuration.
    agent_enabled: bool = False
    agent_max_steps: int = Field(default=8, ge=1, le=50)
    agent_total_timeout_seconds: float = Field(default=60.0, gt=0)
    agent_max_concurrent_runs_per_user: int = Field(default=1, ge=1, le=20)
    agent_rate_limit_requests: int = Field(default=10, ge=1, le=500)
    agent_rate_limit_window_seconds: int = Field(default=60, ge=1, le=86400)
    agent_max_input_chars: int = Field(default=4000, ge=100, le=50000)
    database_url: str

    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)
    password_reset_expire_minutes: int = Field(default=30, gt=0)

    # One-time password reset codes.
    password_reset_otp_expire_minutes: int = Field(default=10, gt=0)
    password_reset_otp_max_attempts: int = Field(default=5, ge=1, le=20)
    password_reset_otp_resend_cooldown_seconds: int = Field(
        default=60, ge=0, le=3600
    )
    password_reset_otp_max_requests_per_account: int = Field(default=5, ge=1)
    password_reset_otp_max_requests_per_ip: int = Field(default=20, ge=1)
    password_reset_otp_request_window_minutes: int = Field(default=60, gt=0)
    password_reset_otp_retention_hours: int = Field(default=24, gt=0)

    # Google Sign-In: comma-separated OAuth client IDs accepted as ID-token
    # audiences (web, iOS and Android clients as configured).
    google_client_ids: str | None = None
    google_require_nonce: bool = True
    google_jwks_cache_ttl_seconds: int = Field(
        default=21600, ge=0, le=86400
    )
    google_auth_rate_limit_requests: int = Field(default=15, ge=1, le=500)
    google_auth_rate_limit_window_seconds: int = Field(
        default=60, ge=1, le=86400
    )

    # Frontend base URL & optional SMTP configuration for password reset emails.
    frontend_url: str = "http://localhost:8081"
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, gt=0, le=65535)
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "no-reply@shopai.ma"
    smtp_use_tls: bool = True

    # No universal FX freshness window exists; this is the deployment default.
    fx_max_age_seconds: int = Field(default=86400, gt=0)

    # Redis is an optional cache: leaving REDIS_URL unset keeps caching disabled.
    redis_url: str | None = None
    cache_enabled: bool = True
    cache_key_prefix: str = Field(
        default="aisa",
        min_length=1,
        max_length=50,
        pattern=r"^[A-Za-z0-9._-]+$",
    )
    cache_default_ttl_seconds: int = Field(default=300, gt=0)
    cache_socket_timeout_seconds: float = Field(default=1.0, gt=0)
    cache_socket_connect_timeout_seconds: float = Field(default=1.0, gt=0)

    @field_validator(
        "redis_url",
        "smtp_host",
        "smtp_user",
        "smtp_password",
        "google_client_ids",
        mode="before",
    )
    @classmethod
    def _blank_optional_str_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("redis_url")
    @classmethod
    def _validate_redis_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.startswith(("redis://", "rediss://", "unix://")):
            raise ValueError("must start with redis://, rediss:// or unix://")
        return value

    @property
    def cache_configured(self) -> bool:
        return self.cache_enabled and self.redis_url is not None

    @property
    def google_client_id_list(self) -> list[str]:
        if not self.google_client_ids:
            return []
        return [
            client_id.strip()
            for client_id in self.google_client_ids.split(",")
            if client_id.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
