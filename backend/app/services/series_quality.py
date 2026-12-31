"""Reversible viewer quality policies for the library's series-name groups."""
import hashlib
import json
from app.models.setting import SystemSetting
from app.services.quality_settings import QUALITY_ORDER

def series_quality_key(name: str) -> str:
    return "series_quality:" + hashlib.sha256(name.encode("utf-8")).hexdigest()

def parse_disabled(value):
    try:
        items = json.loads(value) if value else []
    except (ValueError, TypeError):
        return set(QUALITY_ORDER)
    if not isinstance(items, list):
        return set(QUALITY_ORDER)
    return {q for q in items if isinstance(q, str) and q in QUALITY_ORDER}

async def disabled_for_video(db, video):
    if not video.series_name:
        return set()
    row = await db.get(SystemSetting, series_quality_key(video.series_name))
    return parse_disabled(row.value if row else None)
