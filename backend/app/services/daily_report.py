"""Playback totals for the same completed-view definition used by analytics."""
from datetime import datetime, timedelta, timezone
import json

from sqlalchemy import func, select
from app.models.video import PlaybackSession, TranscodeJob, TranscodeJobStatus

PREFIX = "operations:daily:v1:"


async def collect(db, start, end):
    filters = (PlaybackSession.started_at >= start, PlaybackSession.started_at < end)
    views, sessions, traffic = (await db.execute(select(
        func.count().filter(PlaybackSession.is_completed.is_(True)),
        func.count(PlaybackSession.id), func.coalesce(func.sum(PlaybackSession.bytes_served), 0)
    ).where(*filters))).one()
    qualities = (await db.execute(select(PlaybackSession.quality, func.count(PlaybackSession.id),
        func.coalesce(func.sum(PlaybackSession.bytes_served), 0)).where(*filters,
        PlaybackSession.quality.isnot(None)).group_by(PlaybackSession.quality)
        .order_by(func.count(PlaybackSession.id).desc()).limit(12))).all()
    failed = await db.scalar(select(func.count()).select_from(TranscodeJob).where(
        TranscodeJob.status == TranscodeJobStatus.FAILED, TranscodeJob.updated_at >= start,
        TranscodeJob.updated_at < end))
    return {"start": start.isoformat(), "end": end.isoformat(), "views": int(views),
        "sessions": int(sessions), "traffic_bytes": int(traffic), "failed_transcodes": int(failed),
        "qualities": [{"quality": q, "sessions": n, "traffic_bytes": int(b)} for q, n, b in qualities]}


async def save_previous_day(cache, db_factory, disk, now=None):
    now = now or datetime.now(timezone.utc)
    end = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=1)
    key = PREFIX + start.date().isoformat()
    raw = await cache.get(key)
    if not raw:
        async with db_factory() as db:
            result = await collect(db, start, end)
        result["generated_at"] = now.isoformat()
        result["disk_at_generation"] = {"used": disk.used, "free": disk.free, "total": disk.total}
        raw = json.dumps(result)
        await cache.set(key, raw, ex=35 * 86400)
    await cache.set(PREFIX + "latest", raw, ex=3 * 86400)
