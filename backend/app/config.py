from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/fleetshield"
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 60 * 24
    upload_dir: str = "uploads"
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

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
