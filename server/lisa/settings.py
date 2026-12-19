from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Lisa Backend"
    provider: str = "gemini"
    host: str = "127.0.0.1"
    port: int = 8000
    session_token: str = "change-me-dev-token"
    database_url: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/lisa"
    workspace_root: str = str(Path(__file__).resolve().parents[3])

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
