import json
from datetime import datetime, timezone

from app.services.disk_forecast import forecast


def test_forecast_resists_single_outlier():
    now = datetime(2026, 12, 5, tzinfo=timezone.utc)
    history = {f"2026-12-0{i}": json.dumps({"used": used, "total": 1000})
               for i, used in enumerate([100, 110, 120, 130, 900], 1)}
    result = forecast(history, 100, 1000, now)
    assert result["growth_bytes_per_day"] == 10
    assert result["days_remaining"] == 10


def test_forecast_ignores_invalid_and_future_observations():
    now = datetime(2026, 12, 5, tzinfo=timezone.utc)
    history = {
        "2026-12-01": json.dumps({"used": 100, "total": 1000}),
        "2026-12-02": json.dumps({"used": -10, "total": 1000}),
        "2026-12-03": json.dumps({"used": 1200, "total": 1000}),
        "2026-12-04": "invalid",
        "2026-12-06": json.dumps({"used": 200, "total": 1000}),
    }
    result = forecast(history, 900, 1000, now)
    assert len(result["samples"]) == 1
    assert result["days_remaining"] is None
