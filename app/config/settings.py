from pathlib import Path

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "RGUK Schedule API"
    schedule_page_url: AnyHttpUrl = "https://rguk.ru/students/schedule/"
    request_timeout_seconds: float = 30.0
    refresh_interval_minutes: int = 60
    refresh_on_startup: bool = False
    cache_file: Path = Field(default=Path("data/schedule_cache.json"))
    max_download_files: int = 200
    download_concurrency: int = 8
    schedule_ssl_verify: bool = True
    allow_insecure_ssl_fallback: bool = True
    user_agent: str = (
        "Mozilla/5.0 (compatible; RGUKScheduleAPI/0.1; +https://rguk.ru/students/schedule/)"
    )
    log_level: str = "INFO"


settings = Settings()
