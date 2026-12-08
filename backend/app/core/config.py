"""Application settings loaded from environment variables (see .env.example)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_SECRET = "dev-only-insecure-secret-key-change-me-in-production"  # noqa: S105 - rejected in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # ---- core ----
    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "Guess the Footballer"
    secret_key: SecretStr = SecretStr(_INSECURE_DEFAULT_SECRET)
    daily_seed_secret: SecretStr | None = None
    backend_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    cors_origins_raw: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")
    log_level: str = "INFO"
    log_json: bool | None = None

    # ---- database ----
    database_url: str = "postgresql+asyncpg://gtf:gtf_dev_password@localhost:5432/gtf"
    test_database_url: str | None = None
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False

    # ---- redis ----
    redis_url: str = "redis://localhost:6379/0"
    test_redis_url: str | None = None

    # ---- auth ----
    session_cookie_name: str = "gtf_session"
    csrf_cookie_name: str = "gtf_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    session_ttl_days: int = 30
    cookie_secure: bool | None = None
    cookie_domain: str | None = None
    require_email_verification: bool = False
    password_reset_ttl_minutes: int = 30
    email_verification_ttl_hours: int = 48
    ws_ticket_ttl_seconds: int = 30
    # Guests play without an account; their session (and with it the guest) lasts this long.
    guest_session_ttl_days: int = 30
    # Guest-creation budget for the whole site per hour, on top of the per-IP limit.
    guest_creation_hourly_cap: int = 600

    # ---- Google sign-in (OpenID Connect). Both values come from Google Cloud Console. ----
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    # Default: FRONTEND_URL + /api/v1/auth/google/callback (the API is served under the site's origin).
    google_redirect_uri: str | None = None

    # ---- reverse proxy ----
    # Shared secret the web front end adds to every proxied /api request (free hosting: Vercel to Render).
    # When set, API requests without it are refused, so nobody can call the API around the proxy.
    api_proxy_secret: SecretStr | None = None

    # ---- background jobs ----
    # Run the periodic jobs inside the API process (hosts without a separate worker, e.g. Render's free plan).
    run_worker_in_api: bool = False

    # ---- email ----
    # smtp (Mailpit locally, any SMTP provider) or an HTTPS API: brevo, resend. Some free hosts
    # (Render's free plan) block outbound SMTP ports, so use an API provider there.
    email_provider: Literal["smtp", "brevo", "resend"] = "smtp"
    email_api_key: SecretStr | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_use_tls: bool = False
    smtp_starttls: bool = False
    email_from: str = "Guess the Footballer <no-reply@localhost>"
    # Where contact-form messages are forwarded. Unset = stored in the database only.
    contact_inbox_email: str | None = None

    # ---- rate limiting ----
    rate_limit_enabled: bool = True

    # ---- ingestion ----
    wikimedia_user_agent: str = "GuessTheFootballerIngestion/0.1 (contact: set-WIKIMEDIA_USER_AGENT)"
    wikidata_api_url: str = "https://www.wikidata.org/w/api.php"
    wikidata_sparql_url: str = "https://query.wikidata.org/sparql"
    # Endpoint used only to *discover* candidate QIDs. QLever answers ranking queries over all
    # footballers in about a second, where WDQS often times out. Entity data always comes from Wikidata.
    wikidata_discovery_sparql_url: str | None = "https://qlever.dev/api/wikidata"
    wikipedia_api_url: str = "https://en.wikipedia.org/w/api.php"
    ingestion_request_delay_seconds: float = 1.0

    # ---- gameplay tuning ----
    game_config_json: str | None = None

    @field_validator(
        "cookie_secure", "log_json", "daily_seed_secret", "cookie_domain", "smtp_host",
        "smtp_username", "smtp_password", "game_config_json", "test_database_url", "test_redis_url",
        "wikidata_discovery_sparql_url", "google_client_id", "google_client_secret", "google_redirect_uri",
        "api_proxy_secret", "email_api_key", "contact_inbox_email",
        mode="before",
    )
    @classmethod
    def _empty_string_is_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("database_url", "test_database_url", mode="after")
    @classmethod
    def _asyncpg_url(cls, value: str | None) -> str | None:
        return normalize_database_url(value) if value else value

    @model_validator(mode="after")
    def _validate_production(self) -> Settings:
        if self.environment == "production":
            secret = self.secret_key.get_secret_value()
            if secret == _INSECURE_DEFAULT_SECRET or len(secret) < 32:
                raise ValueError("SECRET_KEY must be set to a random value of at least 32 characters in production")
            if self.cookie_secure is False:
                raise ValueError("COOKIE_SECURE cannot be false in production")
        return self

    # ---- derived values ----
    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins_raw.split(",") if o.strip()]

    @property
    def allowed_ws_origins(self) -> set[str]:
        return {*self.cors_origins, self.frontend_url.rstrip("/")}

    @property
    def secure_cookies(self) -> bool:
        return self.cookie_secure if self.cookie_secure is not None else self.is_production

    @property
    def json_logs(self) -> bool:
        return self.log_json if self.log_json is not None else self.is_production

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def google_callback_url(self) -> str:
        return self.google_redirect_uri or f"{self.frontend_url.rstrip('/')}/api/v1/auth/google/callback"

    @property
    def daily_secret(self) -> bytes:
        secret = self.daily_seed_secret or self.secret_key
        return secret.get_secret_value().encode()


def normalize_database_url(url: str) -> str:
    """Accept the connection strings hosting providers hand out and turn them into asyncpg URLs.

    Neon and Render give ``postgres://`` or ``postgresql://`` URLs with libpq options such as
    ``sslmode=require`` and ``channel_binding=require``. SQLAlchemy's asyncpg driver wants the
    ``postgresql+asyncpg`` scheme and ``ssl=...`` instead, and rejects options it does not know.
    """
    parts = urlsplit(url)
    scheme = parts.scheme
    if scheme in ("postgres", "postgresql"):
        scheme = "postgresql+asyncpg"
    if scheme != "postgresql+asyncpg":
        return url
    query = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key == "sslmode":
            query.append(("ssl", value))
        elif key != "channel_binding":
            query.append((key, value))
    return urlunsplit((scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


@lru_cache
def get_settings() -> Settings:
    return Settings()
