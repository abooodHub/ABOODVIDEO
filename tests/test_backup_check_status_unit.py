from datetime import datetime, timedelta, timezone
import json

from app.services.backup_check_status import read_verification


def test_restore_check_distinguishes_latest_and_stale(tmp_path):
    now = datetime(2026, 1, 20, tzinfo=timezone.utc)
    report = tmp_path / "verification.json"
    assert read_verification(report, "new", now)["state"] == "missing"
    report.write_text(json.dumps({"state": "passed", "checked_at": (now - timedelta(days=2)).isoformat(),
                                  "snapshot": "old"}), encoding="utf-8")
    result = read_verification(report, "new", now)
    assert result["state"] == "passed" and not result["matches_latest"] and not result["stale"]
    assert read_verification(report, "old", now)["matches_latest"]
    assert read_verification(report, "old", now + timedelta(days=10))["stale"]


def test_invalid_and_future_reports_are_not_success(tmp_path):
    now = datetime(2026, 1, 20, tzinfo=timezone.utc)
    report = tmp_path / "verification.json"
    for content in ("{", json.dumps({"state": "passed", "checked_at": "2027-01-01T00:00:00+00:00"}),
                    json.dumps({"state": "passed", "checked_at": "2026-01-01T00:00:00"})):
        report.write_text(content, encoding="utf-8")
        assert read_verification(report, "new", now)["state"] == "invalid"
