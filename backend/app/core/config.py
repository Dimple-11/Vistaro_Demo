from functools import lru_cache
import logging
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

DEV_SECRET_KEY_DEFAULT = "dev-secret-key-vistaro-local-only-change-in-prod"
INSECURE_SECRET_KEYS = {
    DEV_SECRET_KEY_DEFAULT,
    "change-me-to-a-long-random-secret-in-production",
    "secret",
    "changeme",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Vistaro"
    APP_ENV: str = "development"
    DEMO_MODE: bool = True

    SECRET_KEY: str = DEV_SECRET_KEY_DEFAULT
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    INVITE_TOKEN_EXPIRE_HOURS: int = 72

    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"

    DATABASE_URL: str = "postgresql+psycopg://vistaro_app:vistaro_app_pass@localhost:5432/vistaro"
    DATABASE_ADMIN_URL: str = "postgresql+psycopg://vistaro_admin:vistaro_admin_pass@localhost:5432/vistaro"

    REDIS_URL: str = "redis://localhost:6379/0"

    # Single LLM gateway (LiteLLM)
    LLM_PROVIDER: str = "openai"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_API_KEY: str = ""
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSIONS: int = 384

    # Muse multi-provider fallback chain (configured via env)
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    PERPLEXITY_API_KEY: str = ""
    MUSE_LLM_PRIMARY_MODEL: str = "anthropic/claude-sonnet-4-20250514"
    MUSE_LLM_FALLBACK_MODELS: str = "openai/gpt-4o,gemini/gemini-2.0-flash"
    MUSE_LLM_TIMEOUT_SECONDS: int = 30
    MUSE_LLM_MAX_RETRIES: int = 2
    MUSE_DEFAULT_MONTHLY_BUDGET_USD: float = 1.0

    # Muse token encryption (AES-256-GCM with rotation support)
    MUSE_TOKEN_ENCRYPTION_KEY: str = ""
    MUSE_TOKEN_ENCRYPTION_KEY_ID: str = "k1"
    MUSE_TOKEN_ENCRYPTION_OLD_KEYS: str = ""  # comma-separated "key_id:base64key"

    # Muse defaults & feature flags
    MUSE_DEFAULT_TIMEZONE: str = "Asia/Kolkata"
    MUSE_PAYMENTS_ENABLED: bool = False
    MUSE_VIDEO_ENGINE_MODE: str = "mock"  # mock | live
    MUSE_ENABLE_META: bool = False
    MUSE_ENABLE_LINKEDIN_ORG: bool = False
    MUSE_ENABLE_YOUTUBE_UPLOAD: bool = False
    MUSE_JOB_MAX_ATTEMPTS: int = 3
    MUSE_SCHEDULER_TICK_SECONDS: int = 60

    # Phase 2: Social OAuth & Publishing (LinkedIn & X)
    LINKEDIN_CLIENT_ID: str = ""
    LINKEDIN_CLIENT_SECRET: str = ""
    LINKEDIN_REDIRECT_URI: str = ""
    X_CLIENT_ID: str = ""
    X_CLIENT_SECRET: str = ""
    X_REDIRECT_URI: str = ""

    # Phase 2: Stock & AI Images
    PEXELS_API_KEY: str = ""
    PIXABAY_API_KEY: str = ""
    FAL_API_KEY: str = ""
    FAL_WEBHOOK_SECRET: str = ""

    # Phase 3: External GPU Video Render Engine
    MUSE_VIDEO_ENGINE_URL: str = ""
    MUSE_VIDEO_ENGINE_API_KEY: str = ""
    MUSE_VIDEO_ENGINE_WEBHOOK_SECRET: str = ""

    # Phase 4: Growth Channels
    REDDIT_CLIENT_ID: str = ""
    REDDIT_CLIENT_SECRET: str = ""
    REDDIT_USER_AGENT: str = "VistaroMuse/1.0 (+https://vistaro.ai)"
    YOUTUBE_API_KEY: str = ""
    PAGESPEED_API_KEY: str = ""

    # Phase 5: Meta Publishing & Payments (feature-flagged)
    META_APP_ID: str = ""
    META_APP_SECRET: str = ""
    META_REDIRECT_URI: str = ""
    PAYMENT_PROVIDER: str = "razorpay"  # razorpay | stripe
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    GOOGLE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_OAUTH_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_REDIRECT_URI: str = ""

    # Safe URL fetcher limits
    MUSE_FETCH_TIMEOUT_SECONDS: float = 10.0
    MUSE_FETCH_MAX_BYTES: int = 2 * 1024 * 1024  # 2 MB
    MUSE_FETCH_MAX_REDIRECTS: int = 3
    MUSE_FETCH_MAX_CRAWL_PAGES: int = 5
    MUSE_FETCH_ALLOW_PRIVATE_IN_TEST: bool = False

    # Email (Mailpit locally)
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "hello@vistaro.local"
    SMTP_USE_TLS: bool = False

    # Observability
    SENTRY_DSN: str = ""
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = ""
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""

    def llm_model_chain(self) -> list[str]:
        """Ordered model fallback chain for the LiteLLM gateway."""
        chain: list[str] = []
        if self.MUSE_LLM_PRIMARY_MODEL.strip():
            chain.append(self.MUSE_LLM_PRIMARY_MODEL.strip())
        for item in self.MUSE_LLM_FALLBACK_MODELS.split(","):
            candidate = item.strip()
            if candidate and candidate not in chain:
                chain.append(candidate)
        return chain

    def validate_production_settings(self) -> None:
        """Fail fast on insecure defaults when APP_ENV=production."""
        if self.APP_ENV.lower() != "production":
            return
        errors: list[str] = []
        if not self.SECRET_KEY or self.SECRET_KEY in INSECURE_SECRET_KEYS or len(self.SECRET_KEY) < 32:
            errors.append("SECRET_KEY must be a unique random value of at least 32 characters in production.")
        if not self.MUSE_TOKEN_ENCRYPTION_KEY:
            errors.append("MUSE_TOKEN_ENCRYPTION_KEY must be set in production (base64-encoded 32 bytes).")
        if self.DEMO_MODE:
            logger.warning("DEMO_MODE=true while APP_ENV=production; ensure this is intentional.")
        if errors:
            raise RuntimeError("Invalid production configuration: " + " ".join(errors))


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
