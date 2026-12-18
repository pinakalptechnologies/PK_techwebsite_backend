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


class InboxSettings(BaseSettings):
    """Bearer token for reading and editing stored leads. Empty keeps those routes closed."""

    INBOX_TOKEN: str = ""

    model_config = _base_config


class NotifySettings(BaseSettings):
    """Optional lead forwarding. Empty values mean that channel stays off."""

    GOOGLE_SHEETS_WEBHOOK_URL: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_EMAIL: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_NAME: str = "Pinakalp"
    RESEND_API_KEY: str = ""
    LEAD_NOTIFY_EMAIL: str = ""
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    model_config = _base_config


db_settings = DatabaseSettings()  # type: ignore[call-arg]
cors_settings = CorsSettings()  # type: ignore[call-arg]
inbox_settings = InboxSettings()
notify_settings = NotifySettings()
