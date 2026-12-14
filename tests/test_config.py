"""Configuration and Settings Unit Tests."""
import pytest
from pydantic import ValidationError
from app.core.config import Settings


def test_default_settings(monkeypatch):
    # The test runner injects connection URLs and worker settings for its
    # isolated stack. Remove those overrides so this test checks defaults.
    for name in (
        "WEB_CONCURRENCY",
        "REDIS_QUEUE_URL",
        "REDIS_SESSION_URL",
        "REDIS_CACHE_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    s = Settings(
        _env_file=None,
        POSTGRES_PASSWORD="test-only-password",
        DATABASE_URL="postgresql+asyncpg://user:test@localhost:5432/test",
        DATABASE_URL_SYNC="postgresql+psycopg://user:test@localhost:5432/test",
    )
    # The measured RC4 profile uses two workers on its two-CPU API limit.
    assert s.WEB_CONCURRENCY == 2

    # Rule 6: Logical separation of Redis instances
    assert s.REDIS_QUEUE_URL.endswith("/0")
    assert s.REDIS_SESSION_URL.endswith("/1")
    assert s.REDIS_CACHE_URL.endswith("/2")

    # Rule 5: Storage threshold settings
    assert s.STORAGE_SOFT_THRESHOLD_PERCENT == 85.0
    assert s.STORAGE_HARD_THRESHOLD_PERCENT == 95.0
    assert s.STORAGE_MIN_FREE_BYTES == 5368709120  # 5 GiB


def test_allowed_hosts_and_cors_parsing():
    s = Settings(
        ALLOWED_HOSTS="example.com, api.example.com",
        CORS_ORIGINS="http://localhost:3000, https://example.com",
    )
    assert s.ALLOWED_HOSTS == ["example.com", "api.example.com"]
    assert s.CORS_ORIGINS == ["http://localhost:3000", "https://example.com"]


def test_database_secrets_are_required_without_environment_file(monkeypatch):
    for name in ("POSTGRES_PASSWORD", "DATABASE_URL", "DATABASE_URL_SYNC"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_explicit_database_configuration_is_accepted_without_environment_file():
    settings = Settings(
        _env_file=None,
        POSTGRES_PASSWORD="test-only-password",
        DATABASE_URL="postgresql+asyncpg://user:test@db:5432/test",
        DATABASE_URL_SYNC="postgresql+psycopg://user:test@db:5432/test",
    )

    assert settings.POSTGRES_PASSWORD == "test-only-password"
