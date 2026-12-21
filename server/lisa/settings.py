from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Lisa Backend"
    provider: str = Field(
        "gemini",
        validation_alias=AliasChoices("LISA_PROVIDER", "PROVIDER"),
    )
    host: str = Field(
        "127.0.0.1",
        validation_alias=AliasChoices("LISA_HOST", "HOST"),
    )
    port: int = Field(
        8000,
        validation_alias=AliasChoices("LISA_PORT", "PORT"),
    )
    session_token: str = Field(
        "change-me-dev-token",
        validation_alias=AliasChoices("LISA_SESSION_TOKEN", "SESSION_TOKEN"),
    )
    gemini_api_key: str | None = Field(
        None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    gemini_text_model: str = Field(
        "gemini-3.5-flash-lite",
        validation_alias=AliasChoices("LISA_GEMINI_TEXT_MODEL", "GEMINI_TEXT_MODEL"),
    )
    gemini_live_model: str = Field(
        "gemini-live-1",
        validation_alias=AliasChoices("LISA_GEMINI_LIVE_MODEL", "GEMINI_LIVE_MODEL"),
    )
    voice_provider: str = Field(
        "gemini",
        validation_alias=AliasChoices("LISA_VOICE_PROVIDER", "VOICE_PROVIDER"),
    )
    voice_name: str = Field(
        "Fola",
        validation_alias=AliasChoices("LISA_VOICE_NAME", "VOICE_NAME"),
    )
    voice_language: str = Field(
        "en-US",
        validation_alias=AliasChoices("LISA_VOICE_LANGUAGE", "VOICE_LANGUAGE"),
    )
    voice_thinking_level: str = Field(
        "low",
        validation_alias=AliasChoices("LISA_VOICE_THINKING_LEVEL", "VOICE_THINKING_LEVEL"),
    )
    database_url: str = Field(
        "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/lisa",
        validation_alias=AliasChoices("DATABASE_URL", "LISA_DATABASE_URL"),
    )
    memory_db_path: str | None = Field(
        None,
        validation_alias=AliasChoices("LISA_MEMORY_DB_PATH", "MEMORY_DB_PATH"),
    )
    workspace_root: str = Field(
        str(REPO_ROOT),
        validation_alias=AliasChoices("LISA_WORKSPACE_ROOT", "WORKSPACE_ROOT"),
    )

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def persona_path(self) -> Path:
        return Path(self.workspace_root) / "config" / "persona.md"

    @property
    def providers_path(self) -> Path:
        return Path(self.workspace_root) / "config" / "providers.yaml"

    @property
    def tools_config_path(self) -> Path:
        return Path(self.workspace_root) / "config" / "tools.yaml"

    @property
    def resolved_memory_db_path(self) -> Path:
        if self.memory_db_path:
            return Path(self.memory_db_path)
        return Path(self.workspace_root) / "data" / "lisa.db"


settings = Settings()
