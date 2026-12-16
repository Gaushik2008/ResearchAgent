from app.core.config import Settings


def test_settings_defaults():
    """Test that settings have correct defaults."""
    settings = Settings(
        SECRET_KEY="dev-secret-key-for-local-development-only-32chars",
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/research_agent",
    )

    assert settings.ENVIRONMENT == "development"
    assert settings.LOG_LEVEL == "DEBUG"
    assert settings.API_HOST == "0.0.0.0"
    assert settings.API_PORT == 8000
    assert settings.ALGORITHM == "HS256"
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 30
    assert settings.REFRESH_TOKEN_EXPIRE_DAYS == 7
    assert settings.REDIS_URL == "redis://localhost:6379/0"
    assert settings.FAST_MODEL == "nvidia/nemotron-3-nano-30b-a3b"
    assert settings.STRONG_MODEL == "nvidia/nemotron-3-ultra-550b-a55b"


def test_settings_properties():
    """Test settings properties."""
    settings = Settings(
        SECRET_KEY="dev-secret-key-for-local-development-only-32chars",
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/research_agent",
        ENVIRONMENT="development",
    )

    assert settings.is_development is True
    assert settings.is_production is False

    settings_prod = Settings(
        SECRET_KEY="dev-secret-key-for-local-development-only-32chars",
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/research_agent",
        ENVIRONMENT="production",
    )

    assert settings_prod.is_development is False
    assert settings_prod.is_production is True
