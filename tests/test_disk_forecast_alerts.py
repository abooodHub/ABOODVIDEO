import json
from datetime import datetime, timedelta, timezone

from app.services.disk_forecast import forecast


def test_forecast_requires_daily_history_and_handles_flat_usage():
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)
    def samples(values):
        return {(now.date() - timedelta(days=len(values)-i-1)).isoformat():
                json.dumps({"used": value, "total": 1000}) for i, value in enumerate(values)}
    assert forecast(samples([100, 200]), 800, 1000, now)["days_remaining"] is None
    assert forecast(samples([100, 100, 100]), 900, 1000, now)["days_remaining"] is None
    result = forecast(samples([100, 200, 300]), 700, 1000, now)
    assert result["growth_bytes_per_day"] == 100
    assert result["days_remaining"] == 7
    assert result["estimated_date"] == "2027-01-07"
