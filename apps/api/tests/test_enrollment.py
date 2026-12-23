from app.core.config import Settings


def test_registration_defaults() -> None:
    for environment in ("production", "staging", "unknown"):
        assert not Settings(ENVIRONMENT=environment, ALLOW_SELF_REGISTRATION=None).registration_open
    assert Settings(ENVIRONMENT="development", ALLOW_SELF_REGISTRATION=None).registration_open


def test_registration_override() -> None:
    assert not Settings(ENVIRONMENT="development", ALLOW_SELF_REGISTRATION=False).registration_open
    assert Settings(ENVIRONMENT="production", ALLOW_SELF_REGISTRATION=True).registration_open
