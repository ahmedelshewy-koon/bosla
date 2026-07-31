"""Application configuration, loaded from environment variables / `.env`."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Application ---
    ENVIRONMENT: str = "development"
    PROJECT_NAME: str = "Bosla"
    API_V1_PREFIX: str = "/api"
    DEBUG: bool = True

    # --- Security ---
    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 30
    ALGORITHM: str = "HS256"

    # --- Refresh cookie (HttpOnly; never readable from JS) ---
    REFRESH_COOKIE_NAME: str = "bosla_refresh"
    # Narrow path: the cookie is only ever needed by the auth endpoints.
    REFRESH_COOKIE_PATH: str = "/api/auth"
    REFRESH_COOKIE_DOMAIN: str | None = None
    REFRESH_COOKIE_SAMESITE: str = "lax"  # lax | strict | none
    # Dev default False (plain http://localhost). Production ALWAYS forces
    # Secure=True regardless of this flag — see `refresh_cookie_secure`.
    REFRESH_COOKIE_SECURE: bool = False

    # --- Reverse proxy ---
    # Number of trusted proxies in front of the app. 0 = trust only the
    # direct socket peer (never X-Forwarded-For). N>0 = take the Nth-from-last
    # X-Forwarded-For entry (set by *our* proxy, not the client).
    TRUSTED_PROXY_COUNT: int = 0

    # --- Redis (rate limiting + background jobs) ---
    REDIS_URL: str | None = None
    # fail_open=False: if Redis is down, protected endpoints return 503
    # rather than silently running unlimited (production-safe default).
    RATE_LIMIT_FAIL_OPEN: bool = False
    RATE_LIMIT_ENABLED: bool = True

    # --- Database ---
    DATABASE_URL: str = "postgresql+psycopg://bosla:bosla_password@localhost:5432/bosla"

    # --- CORS ---
    BACKEND_CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"]
    )

    # --- Background jobs (Track E) ---
    EXPORT_DIR: str = "storage/exports"
    JOB_QUEUE_NAME: str = "bosla-jobs"
    EXPORT_RETENTION_HOURS: int = 24
    JOB_RETENTION_DAYS: int = 7
    # Row-count threshold above which confirm/reprocess should run as a
    # background job. The synchronous endpoints stay available for small
    # imports (documented small-workload path).
    JOB_SYNC_ROW_THRESHOLD: int = 5_000

    # --- Uploads ---
    UPLOAD_DIR: str = "storage/uploads"
    MAX_UPLOAD_SIZE_MB: int = 50
    MAX_IMPORT_ROWS: int = 200_000
    MAX_IMPORT_COLUMNS: int = 300
    MAX_IMPORT_SHEETS: int = 20
    MAX_CELL_CHARS: int = 32_767  # Excel's own per-cell limit; guards CSV too
    MAX_UNCOMPRESSED_SIZE_MB: int = 400  # zip-bomb guard for xlsx packages

    # --- Localization ---
    DEFAULT_CURRENCY: str = "SAR"
    DEFAULT_TIMEZONE: str = "Asia/Riyadh"
    DEFAULT_LOCALE: str = "ar"

    # --- Rate limiting (per minute unless noted; 0 disables one limit) ---
    UPLOAD_RATE_LIMIT_PER_MINUTE: int = 10
    RATE_LIMIT_LOGIN_PER_MINUTE: int = 10
    RATE_LIMIT_REFRESH_PER_MINUTE: int = 30
    RATE_LIMIT_CONFIRM_PER_MINUTE: int = 6
    RATE_LIMIT_EXPORT_PER_MINUTE: int = 12
    RATE_LIMIT_HEAVY_QUERY_PER_MINUTE: int = 60
    RATE_LIMIT_ADMIN_ACTIONS_PER_MINUTE: int = 20
    RATE_LIMIT_INVITATION_CREATE_PER_MINUTE: int = 20
    RATE_LIMIT_INVITATION_RESEND_PER_MINUTE: int = 20
    RATE_LIMIT_INVITATION_CANCEL_PER_MINUTE: int = 20

    # --- Bootstrap admin ---
    FIRST_ADMIN_EMAIL: str = "admin@bosla.local"
    FIRST_ADMIN_PASSWORD: str = "Admin@12345"
    FIRST_ADMIN_NAME: str = "مدير النظام"

    # --- GA4 reporting integration (Google OAuth) ---
    # Frontend origin used to build the browser redirect target after the
    # Google OAuth callback (the callback itself is a backend route).
    FRONTEND_URL: str = "http://localhost:5173"
    GOOGLE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_OAUTH_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/integrations/ga4/oauth/callback"
    # A separate key is mandatory before OAuth can start. It must not reuse
    # SECRET_KEY, so signing and credential encryption rotate independently.
    GA4_TOKEN_ENCRYPTION_KEY: str | None = None
    # Used only to *suggest* the right property during selection — never to
    # bypass explicit admin confirmation.
    ISH7AN_GA4_DOMAIN: str = "ish7an.kounworld.com"
    RATE_LIMIT_SITE_ANALYTICS_PER_MINUTE: int = 30
    GA4_REPORT_CACHE_TTL_SECONDS: int = 300
    GA4_REALTIME_CACHE_TTL_SECONDS: int = 15
    # Phase 4 keeps every external connector unavailable by default.
    EXTERNAL_CONNECTORS_ENABLED: bool = False

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string as well as a JSON list."""
        if isinstance(value, str) and not value.startswith("["):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _use_psycopg_driver(cls, value: object) -> object:
        """Managed Postgres providers hand out a bare postgresql:// URL; we need
        the psycopg (v3) driver explicitly, since psycopg2 isn't installed."""
        if isinstance(value, str) and value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def refresh_cookie_secure(self) -> bool:
        """Secure flag for the refresh cookie. Production can never disable it."""
        return True if self.is_production else self.REFRESH_COOKIE_SECURE


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
