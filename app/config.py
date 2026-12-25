from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_base_config = SettingsConfigDict(
    env_file=".env",
    env_file_encoding="utf-8",
    env_ignore_empty=True,
    extra="ignore",
)


_POSTGRES_SSL_MODES = {
    "disable",
    "allow",
    "prefer",
    "require",
    "verify-ca",
    "verify-full",
}


class DatabaseSettings(BaseSettings):
    POSTGRES_SERVER: str
    POSTGRES_PORT: int
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    POSTGRES_ECHO: bool = False
    POSTGRES_SSL: str = "require"

    model_config = _base_config

    @field_validator("POSTGRES_SSL")
    @classmethod
    def validate_postgres_ssl(cls, value: str) -> str:
        mode = value.strip().lower()
        if mode not in _POSTGRES_SSL_MODES:
            allowed = ", ".join(sorted(_POSTGRES_SSL_MODES))
            raise ValueError(f"POSTGRES_SSL must be one of: {allowed}")
        return mode

    @property
    def POSTGRES_URL(self) -> str:
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
            f"?ssl={self.POSTGRES_SSL}"
        )


class CorsSettings(BaseSettings):
    CORS_ALLOWED_ORIGINS: str = "http://localhost:5175,http://127.0.0.1:5175"
    FRONTEND_URL: str = "http://localhost:5175"

    model_config = _base_config

    @property
    def allowed_origins(self) -> list[str]:
        origins = [
            origin.strip()
            for origin in self.CORS_ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins


class SyncSettings(BaseSettings):
    """Hourly Google Sheets offload + permanent purge settings."""

    SYNC_ENABLED: bool = True
    SYNC_INTERVAL_SECONDS: int = 3600
    SYNC_STARTUP_DELAY_SECONDS: int = 60
    LEAD_RETENTION_HOURS: int = 3
    SYNC_BATCH_SIZE: int = 200
    SYNC_JOB_SECRET: str = ""
    GOOGLE_SHEETS_WEBHOOK_URL: str = ""
    GOOGLE_SHEETS_WEBHOOK_SECRET: str = ""
    GOOGLE_SHEET_URL: str = ""

    model_config = _base_config

    @property
    def sheets_configured(self) -> bool:
        return bool(self.GOOGLE_SHEETS_WEBHOOK_URL and self.GOOGLE_SHEETS_WEBHOOK_SECRET)


class NotifySettings(BaseSettings):
    """SMTP settings for the PII-free hourly summary email and sync failure alerts."""

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_EMAIL: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_NAME: str = "Pinakalp"
    LEAD_NOTIFY_EMAIL: str = ""

    model_config = _base_config

    @property
    def notify_emails(self) -> list[str]:
        emails: list[str] = []
        seen: set[str] = set()
        for raw in self.LEAD_NOTIFY_EMAIL.split(","):
            addr = raw.strip()
            key = addr.lower()
            if addr and key not in seen:
                seen.add(key)
                emails.append(addr)
        return emails

    @property
    def smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST and self.notify_emails)


db_settings = DatabaseSettings()  # type: ignore[call-arg]
cors_settings = CorsSettings()  # type: ignore[call-arg]
sync_settings = SyncSettings()
notify_settings = NotifySettings()
