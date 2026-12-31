"""Playback quality telemetry and operational monitoring."""
import json
import logging
import re
import shutil
from datetime import datetime, timezone
from urllib.parse import urlsplit
import httpx

from app.core.config import settings
from app.core.redis import get_cache_client
from app.models.setting import SystemSetting
from app.services.object_storage import seal_config, open_config

KEY = "monitoring_v1"
DEFAULT = {"enabled": False, "telegram_token": "", "telegram_chat": "", "discord_url": "",
           "disk_percent": 85, "stall_percent": 15, "min_samples": 5}


class _RedactWebhook(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        message = re.sub(r"bot[0-9]+:[A-Za-z0-9_-]+", "bot[redacted]", message)
        message = re.sub(r"(/api/webhooks/)[^\s?]+", r"\1[redacted]", message)
        record.msg, record.args = message, ()
        return True


logging.getLogger("httpx").addFilter(_RedactWebhook())


def hour(now=None):
    return int((now or datetime.now(timezone.utc)).timestamp()) // 3600


def discord_valid(url):
    p = urlsplit(url)
    return p.scheme == "https" and p.netloc in ("discord.com", "discordapp.com") and p.path.startswith("/api/webhooks/") and not p.query and not p.fragment


async def policy(db):
    row = await db.get(SystemSetting, KEY)
    return {**DEFAULT, **open_config(row.value)} if row else dict(DEFAULT)


async def record(cache, video_id, country, device, kind, milliseconds):
    if kind not in ("startup", "stall", "error", "playing"):
        return
    device = device if device in ("desktop", "mobile", "tablet") else "other"
    country = country if country and len(country) == 2 and country.isalpha() else "XX"
    bucket = hour()
    pipe = cache.pipeline(transaction=False)
    for key in (f"qoe:hour:{bucket}", f"qoe:video:{video_id}:{bucket}",
                f"qoe:region:{country}:{device}:{bucket}"):
        pipe.hincrby(key, kind + "_count", 1)
        pipe.hincrby(key, kind + "_ms", max(0, min(int(milliseconds), 3600000)))
        pipe.expire(key, 35 * 86400)
    if kind == "error":
        pipe.zincrby(f"qoe:errors:{bucket}", 1, str(video_id))
        pipe.expire(f"qoe:errors:{bucket}", 35 * 86400)
    pipe.zincrby(f"qoe:regions:{bucket}:{kind}", max(1, milliseconds), f"{country}:{device}")
    pipe.expire(f"qoe:regions:{bucket}:{kind}", 35 * 86400)
    await pipe.execute()


def summarize(rows):
    result = {}
    for row in rows:
        for key, value in row.items():
            result[key] = result.get(key, 0) + int(value)
    playing = result.get("playing_ms", 0)
    stalled = result.get("stall_ms", 0)
    result["stall_percent"] = round(100 * stalled / (playing + stalled), 2) if playing + stalled else 0
    count = result.get("startup_count", 0)
    result["startup_ms"] = round(result.get("startup_ms", 0) / count) if count else 0
    return result


async def totals(cache, hours=24):
    pipe = cache.pipeline(transaction=False)
    for n in range(hours):
        pipe.hgetall(f"qoe:hour:{hour()-n}")
    return summarize(await pipe.execute())


async def rankings(cache, hours=24):
    pipe = cache.pipeline(transaction=False)
    for n in range(hours):
        pipe.zrevrange(f"qoe:errors:{hour()-n}", 0, 19, withscores=True)
        pipe.zrevrange(f"qoe:regions:{hour()-n}:stall", 0, 19, withscores=True)
    rows = await pipe.execute()
    errors, regions = {}, {}
    for index, values in enumerate(rows):
        target = errors if index % 2 == 0 else regions
        for name, score in values:
            target[name] = target.get(name, 0) + score
    return {"video_errors": sorted(errors.items(), key=lambda x: -x[1])[:10],
            "stall_regions_ms": sorted(regions.items(), key=lambda x: -x[1])[:10]}


async def deliver(cfg, message):
    results = []
    async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
        if cfg.get("telegram_token") and cfg.get("telegram_chat"):
            try:
                r = await client.post("https://api.telegram.org/bot" + cfg["telegram_token"] + "/sendMessage",
                                      json={"chat_id": cfg["telegram_chat"], "text": message})
                results.append(r.is_success)
            except httpx.HTTPError:
                results.append(False)
        if cfg.get("discord_url") and discord_valid(cfg["discord_url"]):
            try:
                r = await client.post(cfg["discord_url"], json={"content": message, "allowed_mentions": {"parse": []}})
                results.append(r.is_success)
            except httpx.HTTPError:
                results.append(False)
    return bool(results) and all(results)


async def check(db):
    cfg = await policy(db)
    cache = get_cache_client()
    stats = await totals(cache, 1)
    disk = shutil.disk_usage(settings.STORAGE_BASE_PATH)
    percent = 100 * disk.used / disk.total
    issues = []
    codes = []
    if percent >= cfg["disk_percent"]:
        codes.append("disk")
        issues.append(f"التخزين {percent:.1f}%")
    if stats.get("startup_count", 0) >= cfg["min_samples"] and stats["stall_percent"] >= cfg["stall_percent"]:
        codes.append("stall")
        issues.append(f"تقطيع التشغيل {stats['stall_percent']}%")
    if stats.get("error_count", 0) >= cfg["min_samples"]:
        codes.append("errors")
        issues.append(f"أخطاء التشغيل {stats['error_count']}")
    from app.core.redis import get_queue_client
    queue = get_queue_client()
    workers = await queue.smembers("worker:registered_workers")
    if not any([await queue.exists(f"worker:heartbeat:{w}") for w in workers]):
        codes.append("worker")
        issues.append("عامل التحويل غير متصل")
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as client:
            health = await client.get("http://backend:8000/readiness")
            healthy = health.is_success
    except httpx.HTTPError:
        healthy = False
    if not healthy:
        codes.append("api")
        issues.append("خدمة واجهة البث تحتاج مراجعة")
    previous = await cache.get("monitor:last_issues")
    current = json.dumps(codes)
    await cache.set("monitor:status", json.dumps({"issues": issues, "disk_percent": round(percent, 1),
                    "checked_at": datetime.now(timezone.utc).isoformat()}), ex=1800)
    if cfg["enabled"] and issues and current != previous:
        if await deliver(cfg, "ABOODVIDEO\n" + "\n".join(issues)):
            await cache.set("monitor:last_issues", current)
    elif not issues:
        await cache.delete("monitor:last_issues")
    # Period summaries are sent once per UTC day/week after successful delivery.
    now = datetime.now(timezone.utc)
    for period, hours in ((now.strftime("%Y-%m-%d"), 24), (now.strftime("%G-W%V"), 168)):
        key = f"monitor:report:{hours}:{period}"
        if cfg["enabled"] and not await cache.exists(key):
            data = await totals(cache, hours)
            if await deliver(cfg, f"ABOODVIDEO | {hours}h\n{json.dumps(data, ensure_ascii=False)}"):
                await cache.set(key, "1", ex=9*86400)
