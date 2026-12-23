from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Vistaro"
    APP_ENV: str = "development"
    DEMO_MODE: bool = True

    SECRET_KEY: str = "dev-secret-key-vistaro-local-only-change-in-prod"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"

    DATABASE_URL: str = "postgresql+psycopg://vistaro_app:vistaro_app_pass@localhost:5432/vistaro"
    DATABASE_ADMIN_URL: str = "postgresql+psycopg://vistaro_admin:vistaro_admin_pass@localhost:5432/vistaro"

    REDIS_URL: str = "redis://localhost:6379/0"

    LLM_PROVIDER: str = "openai"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_API_KEY: str = ""
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSIONS: int = 384

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "hello@vistaro.local"
    SMTP_USE_TLS: bool = False

    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = ""
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
