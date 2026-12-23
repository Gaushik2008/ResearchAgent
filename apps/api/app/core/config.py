from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    ENVIRONMENT: str = "development"
    ALLOW_SELF_REGISTRATION: bool | None = None
    LOG_LEVEL: str = "DEBUG"
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    SECRET_KEY: str = Field(default="dev-secret-key-for-local-development-only-32chars", min_length=32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Database
    DATABASE_URL: str = Field(default="postgresql+asyncpg://postgres:postgres@localhost:5432/research_agent", description="PostgreSQL async connection string")

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Model Provider
    MODEL_PROVIDER_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    MODEL_PROVIDER_API_KEY: str = ""
    FAST_MODEL: str = "nvidia/nemotron-3-nano-30b-a3b"
    STRONG_MODEL: str = "nvidia/nemotron-3-ultra-550b-a55b"

    # Research Services
    TAVILY_API_KEY: str | None = None
    BRAVE_SEARCH_API_KEY: str | None = None
    ARXIV_API_KEY: str | None = None
    OPENALEX_API_KEY: str | None = None
    CROSSREF_API_KEY: str | None = None

    # Budget Limits
    MAX_MODEL_CALLS: int = 100
    MAX_INPUT_TOKENS: int = 500000
    MAX_OUTPUT_TOKENS: int = 100000
    MAX_TOOL_CALLS: int = 50
    MAX_CONCURRENT_TASKS: int = 5
    MAX_SOURCES: int = 30
    MAX_EXECUTION_TIME_SECONDS: int = 1800
    MAX_AGENT_RETRIES: int = 3
    MAX_REPORT_REVISIONS: int = 2
    MAX_ESTIMATED_COST_USD: float = 5.00

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Observability
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://localhost:4317"
    OTEL_SERVICE_NAME: str = "research-agent"
    ENABLE_TRACING: bool = True

    # Frontend
    NEXT_PUBLIC_API_URL: str = "http://localhost:8000"
    NEXT_PUBLIC_WS_URL: str = "ws://localhost:8000"
    NEXT_PUBLIC_APP_NAME: str = "ResearchForge AI"
    NEXT_PUBLIC_APP_URL: str = "http://localhost:3000"

    # Email (optional)
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAIL_FROM: str = "noreply@researchforge.ai"

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT.lower() == "development"

    @property
    def registration_open(self) -> bool:
        if self.ALLOW_SELF_REGISTRATION is None:
            return self.is_development
        return self.ALLOW_SELF_REGISTRATION

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
