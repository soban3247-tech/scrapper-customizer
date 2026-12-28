"""Typed application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Server-side settings. Secret values must never reach browser bundles."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    ai_provider: Literal["openai", "groq"] = "openai"
    ai_api_key: SecretStr | None = None
    ai_model: str | None = None
    openai_api_key: SecretStr | None = None
    tailoring_model: str = "gpt-4.1-mini"
    database_url: str | None = None
    migration_database_url: str | None = None
    supabase_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    supabase_jwks_url: str | None = None
    jwt_clock_skew_seconds: int = Field(default=30, ge=0, le=120)

    @property
    def provider_key(self) -> SecretStr | None:
        if self.ai_provider == "groq":
            return self.ai_api_key
        if self.ai_api_key and self.ai_api_key.get_secret_value().startswith("gsk_"):
            return None
        return self.ai_api_key or self.openai_api_key

    @property
    def provider_model(self) -> str:
        if self.ai_model:
            return self.ai_model
        return "openai/gpt-oss-120b" if self.ai_provider == "groq" else self.tailoring_model

    @property
    def jwt_issuer(self) -> str | None:
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer.rstrip("/")
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1"
        return None

    @property
    def jwks_url(self) -> str | None:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.jwt_issuer:
            return f"{self.jwt_issuer}/.well-known/jwks.json"
        return None


@lru_cache
def get_settings() -> Settings:
    return Settings()
