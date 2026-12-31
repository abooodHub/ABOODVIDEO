from app.services.monitoring import summarize, discord_valid, _RedactWebhook
import logging


def test_quality_summary():
    result = summarize([{"playing_ms": 900, "stall_ms": 100, "startup_ms": 800, "startup_count": 2}])
    assert result["stall_percent"] == 10
    assert result["startup_ms"] == 400
    assert summarize([])["stall_percent"] == 0


def test_webhook_allowlist_and_redaction():
    assert discord_valid("https://discord.com/api/webhooks/123/token")
    assert not discord_valid("https://discord.com.evil.test/api/webhooks/123/token")
    record = logging.LogRecord("httpx", 20, "", 0, "https://discord.com/api/webhooks/123/secret", (), None)
    _RedactWebhook().filter(record)
    assert "secret" not in record.getMessage()
