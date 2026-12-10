from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from MARKO_* environment variables (and .env locally)."""

    model_config = SettingsConfigDict(env_prefix="MARKO_", env_file=".env", extra="ignore")

    environment: Literal["local", "test", "production"] = "local"

    # Largest returns file accepted by /optimize-portfolio.
    max_upload_bytes: int = 5 * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
