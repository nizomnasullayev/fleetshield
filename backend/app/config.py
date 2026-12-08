from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/fleetshield"
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 60 * 24
    upload_dir: str = "uploads"
    auto_migrate: bool = True  # apply database migrations when the backend starts
    cors_origins: str = "http://localhost:5173"
    alert_window_days: int = 30
    max_upload_mb: int = 10

    # Optional: lets the CDL scanner read the FRONT of a license with Claude when there is no barcode.
    # Leave empty to use barcode reading only (nothing is sent outside your server).
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"

    # Log the text read from each CDL (personal data!) to help tune the reader. Keep off in production.
    cdl_debug: bool = False

    # After reading a VIN from a registration, get make/model/year from NHTSA's free VIN decoder.
    # Only the VIN is sent. Set to false to keep registration scans fully offline.
    vin_lookup: bool = True

    # FMCSA lookups use public open data. A free Socrata app token is optional (higher rate limits).
    socrata_app_token: str = ""
    # How long a carrier's FMCSA data is reused before it is downloaded again.
    fmcsa_cache_hours: int = 12

    # Email reminders. Any SMTP provider works (Gmail/Google Workspace with an app password,
    # Outlook, Zoho, SendGrid, Amazon SES...). Leave SMTP_HOST empty to turn email off.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # e.g. "FleetShield <alerts@yourcompany.com>"; defaults to SMTP_USER
    smtp_security: str = "starttls"  # starttls (port 587), ssl (port 465) or none
    reminder_hour: int = 8  # daily reminder emails go out at this hour (server's local time)
    reminders_scheduler: bool = True  # the background job that sends them
    app_url: str = "http://localhost:5173"  # link in the emails

    # Telegram reminders: a bot token from @BotFather. Leave empty to turn Telegram off.
    telegram_bot_token: str = ""
    telegram_polling: bool = True  # read the bot's messages (needed to connect chats)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and (self.smtp_from or self.smtp_user))

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
