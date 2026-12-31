"""Bounded, hourly playback measurements. Client reports are estimates."""
from datetime import datetime, timezone

QUALITIES = {"360p", "480p", "720p", "1080p", "1440p", "2160p"}
KINDS = {"startup", "stall", "error", "playing", "switch", "switch_failed", "hls_error"}
REASONS = {"manifest", "fragment", "network", "media", "timeout", "other"}


def hour():
    return int(datetime.now(timezone.utc).timestamp()) // 3600


async def record_insight(cache, owner_id, kind=None, milliseconds=0, quality_bytes=None,
                         video_id=None, reason=None, quality=None):
    bucket = hour()
    pipe = cache.pipeline(transaction=False)
    scopes = ["all", str(owner_id)]
    if video_id is not None:
        scopes.append("video:" + str(video_id))
    for scope in scopes:
        key = f"playback-insights:v1:{scope}:{bucket}"
        if kind in KINDS:
            pipe.hincrby(key, kind + "_count", 1)
            pipe.hincrby(key, kind + "_ms", min(3600000, max(0, int(milliseconds))))
            if reason in REASONS and kind in ("hls_error", "switch_failed", "error"):
                pipe.hincrby(key, "reason:" + reason, 1)
            if quality in QUALITIES:
                pipe.hincrby(key, "events:" + quality + ":" + kind, 1)
        for quality, size in (quality_bytes or {}).items():
            if quality in QUALITIES and 0 < size <= 536870912:
                pipe.hincrby(key, "bytes:" + quality, int(size))
        pipe.expire(key, 35 * 86400)
    await pipe.execute()


async def insight_totals(cache, scope, days):
    pipe = cache.pipeline(transaction=False)
    current_hour = hour()
    for offset in range(days * 24):
        pipe.hgetall(f"playback-insights:v1:{scope or 'all'}:{current_hour - offset}")
    rows = await pipe.execute()
    totals = {}
    for row in rows:
        for key, value in row.items():
            if isinstance(key, bytes):
                key = key.decode()
            totals[key] = totals.get(key, 0) + int(value)
    def average(kind):
        count = totals.get(kind + "_count", 0)
        return round(totals.get(kind + "_ms", 0) / count) if count else None
    playing, stalled = totals.get("playing_ms", 0), totals.get("stall_ms", 0)
    return {"startup_ms": average("startup"), "switch_ms": average("switch"),
            "switch_count": totals.get("switch_count", 0), "errors": totals.get("error_count", 0),
            "switch_failures": totals.get("switch_failed_count", 0), "hls_errors": totals.get("hls_error_count", 0),
            "reasons": {r: totals.get("reason:" + r, 0) for r in sorted(REASONS)},
            "quality_events": {q: {k: totals.get("events:" + q + ":" + k, 0) for k in sorted(KINDS)}
                               for q in sorted(QUALITIES)},
            "stall_percent": round(100 * stalled / (playing + stalled), 2) if playing + stalled else None,
            "quality_bytes": {q: totals.get("bytes:" + q, 0) for q in sorted(QUALITIES, key=lambda q: int(q[:-1]))}}
