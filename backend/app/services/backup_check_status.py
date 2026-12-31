"""Interpret isolated restore checks without opening or restoring a database."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path


def read_verification(path: Path, newest_name: str | None, now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    try:
        if path.is_symlink() or not path.is_file():
            return {"state": "missing", "stale": True}
        if path.stat().st_size > 65536:
            raise ValueError("Oversized verification report")
        data = json.loads(path.read_text(encoding="utf-8"))
        checked = datetime.fromisoformat(data["checked_at"])
        if checked.tzinfo is None or checked > now or data["state"] not in ("passed", "failed"):
            raise ValueError("Invalid verification report")
        return {"state": data["state"], "checked_at": checked.isoformat(),
                "snapshot": data.get("snapshot"),
                "matches_latest": bool(newest_name and data.get("snapshot") == newest_name),
                "stale": now - checked > timedelta(days=9)}
    except (OSError, ValueError, TypeError, KeyError):
        return {"state": "invalid", "stale": True}
