from functools import lru_cache
import os
import secrets
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

_EPHEMERAL_RUNTIME_JWT_SECRET = secrets.token_urlsafe(32)
_DB_URL_PLACEHOLDERS = (
    "your_supabase_db_password",
    "your_project_ref",
    "[your-password]",
    "[your-project-ref]",
    "_default_value",
)


class Settings(BaseSettings):
    app_name: str = "BankSathi Rural Banking & ScamGuard API"
    app_version: str = "1.0.0"
    app_env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = "sqlite:///./banksathi.db"
    sync_verify_key: str = "SYNC_VERIFY_KEY_DEFAULT_VALUE"
    firebase_project_id: str = "gen-lang-client-0766244733"

    # Session JWT settings for Supabase PostgreSQL DB authentication
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    supabase_jwt_secret: str = ""

    admin_emails: str = ""
    verifier_emails: str = ""
    firebase_allow_unverified_offline_demo: bool = False
    require_app_check: bool = False

    allowed_origins: str = "http://localhost:8000,http://127.0.0.1:8000,http://10.0.2.2:8000"
    rate_limit_per_min: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        env = (self.app_env or "").strip().lower()
        if env in {"production", "prod"}:
            return True
        return os.getenv("RENDER", "").strip().lower() == "true"

    @property
    def cors_origins(self) -> List[str]:
        explicit_origins = os.getenv("ALLOWED_ORIGINS")
        if self.is_production and (explicit_origins is None or not explicit_origins.strip()):
            origins: List[str] = []
        else:
            origins = [
                item.strip().rstrip("/")
                for item in self.allowed_origins.split(",")
                if item.strip() and item.strip() != "*"
            ]
        render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url and render_url not in origins:
            origins.append(render_url)
        if origins:
            return origins
        return [] if self.is_production else ["http://127.0.0.1:8000"]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def verifier_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.verifier_emails.split(",") if e.strip()}

    @property
    def is_postgres(self) -> bool:
        lower = (self.database_url or "").lower()
        return lower.startswith("postgresql") or lower.startswith("postgres://")

    @property
    def is_hmac_key_configured(self) -> bool:
        k = (self.sync_verify_key or "").strip()
        return bool(k) and not k.endswith("_DEFAULT_VALUE") and not k.startswith("YOUR_")

    @property
    def is_jwt_secret_configured(self) -> bool:
        raw = (self.jwt_secret_key or "").strip()
        return bool(raw) and not raw.endswith("_DEFAULT_VALUE") and not raw.startswith("YOUR_")

    @property
    def effective_jwt_secret(self) -> str:
        if self.is_jwt_secret_configured:
            return self.jwt_secret_key.strip()
        return _EPHEMERAL_RUNTIME_JWT_SECRET

    def validate_production_settings(self) -> List[str]:
        """Fail fast on unsafe production settings; return non-fatal warnings."""
        if not self.is_production:
            return []

        errors: List[str] = []
        warnings: List[str] = []

        db_url_lower = (self.database_url or "").strip().lower()
        if not self.is_postgres or any(p in db_url_lower for p in _DB_URL_PLACEHOLDERS):
            errors.append(
                "DATABASE_URL must be a valid PostgreSQL connection string in production "
                "(SQLite fallback and placeholder values are disabled in production)."
            )

        if not self.is_jwt_secret_configured:
            errors.append(
                "JWT_SECRET_KEY must be explicitly set in production "
                "(ephemeral per-process JWT secrets are not allowed in production)."
            )
        elif len(self.jwt_secret_key.strip()) < 32:
            warnings.append("JWT_SECRET_KEY is shorter than 32 characters; use a 32+ character random secret.")

        if self.firebase_allow_unverified_offline_demo:
            errors.append(
                "FIREBASE_ALLOW_UNVERIFIED_OFFLINE_DEMO must be false in production."
            )

        if not self.is_hmac_key_configured:
            warnings.append(
                "SYNC_VERIFY_KEY is not configured; delta-sync packages will use unkeyed sha256 fallback."
            )

        if all(
            any(h in o for h in ("localhost", "127.0.0.1", "10.0.2.2"))
            for o in self.cors_origins
        ) and self.cors_origins:
            warnings.append(
                "ALLOWED_ORIGINS only lists local/emulator origins; set ALLOWED_ORIGINS if serving browser clients."
            )

        if errors:
            raise RuntimeError("Invalid production configuration: " + " | ".join(errors))

        return warnings


@lru_cache
def get_settings() -> Settings:
    return Settings()
