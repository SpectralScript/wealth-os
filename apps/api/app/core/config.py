from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "WealthQuant API"
    app_version: str = "0.1.0"
    environment: str = Field(default="development", validation_alias="APP_ENV")
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    database_url: str = "sqlite:///./wealth_quant.db"

    jwt_secret_key: str = "dev-only-change-me-please-rotate-before-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "wealth_quant"
    postgres_user: str = "wealth_quant"

    redis_url: str = "redis://localhost:6379/0"

    broker_live_trading_enabled: bool = False

    tushare_token: str | None = None
    tushare_base_url: str = "https://api.tushare.pro"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
