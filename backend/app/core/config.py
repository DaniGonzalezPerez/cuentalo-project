"""Application settings via pydantic-settings."""
from __future__ import annotations

from pydantic import ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://cuadralo:cuadralo_secret@db:5432/cuadralo"
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    TELEGRAM_BOT_TOKEN: str = ""
    BUSINESS_ID: str = ""
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    GLM4_API_KEY: str = ""
    GLM4_MODEL: str = "glm-4-plus"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"
    OLLAMA_MODEL: str = "glm-4.7-flash"

    model_config = ConfigDict(env_file=".env", extra="ignore")


settings = Settings()
