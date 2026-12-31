"""Periodic disk observations and sustained resource alerts in the API service."""
import asyncio
import json
import logging
import shutil
import uuid
from datetime import datetime, timezone

from app.core.config import settings
from app.core.database import get_db_context
from app.core.redis import get_cache_client
from app.services import daily_report, disk_forecast, monitoring
from app.services.system_telemetry import read_system_telemetry

log = logging.getLogger(__name__)
STATUS = "operations:monitor:v1"


async def sample():
    cache = get_cache_client()
    token = uuid.uuid4().hex
    lock = STATUS + ":lock"
    if not await cache.set(lock, token, nx=True, ex=240):
        return
    try:
        disk, resources = await asyncio.gather(
            asyncio.to_thread(shutil.disk_usage, settings.STORAGE_BASE_PATH),
            asyncio.to_thread(read_system_telemetry))
        await disk_forecast.observe(cache, disk.used, disk.total)
        issues, codes = [], []
        async with get_db_context() as db:
            policy = await monitoring.policy(db)
        playback = await monitoring.totals(cache, 1)
        disk_percent = 100 * disk.used / disk.total
        if disk_percent >= policy['disk_percent']:
            codes.append('disk')
            issues.append(f'التخزين {disk_percent:.1f}%')
        history = await cache.hgetall(disk_forecast.KEY)
        forecast = disk_forecast.forecast(history, disk.free, disk.total)
        days = forecast['days_remaining']
        if days is not None and days <= 14 and disk_percent < policy['disk_percent']:
            codes.append('disk_forecast')
            issues.append(f'التخزين قد يمتلئ خلال {days:.1f} يوم حسب معدل النمو')
        if playback.get('startup_count', 0) >= policy['min_samples'] and playback.get('stall_percent', 0) >= policy['stall_percent']:
            codes.append('playback_stall')
            issues.append(f"تقطيع التشغيل {playback['stall_percent']}% خلال ساعة")
        if playback.get('error_count', 0) >= policy['min_samples']:
            codes.append('playback_errors')
            issues.append(f"أخطاء التشغيل {playback['error_count']} خلال ساعة")
        for metric, label in (("cpu_percent", "المعالج"), ("memory_percent", "الذاكرة")):
            key = STATUS + ":high:" + metric
            if resources.get(metric) is not None and resources[metric] >= 90:
                count = await cache.incr(key)
                await cache.expire(key, 1200)
                if count >= 3:
                    codes.append(metric)
                    issues.append(f"استخدام {label} مرتفع باستمرار ({resources[metric]}%)")
            else:
                await cache.delete(key)
        # PSI full measures time when all non-idle tasks are stalled on I/O.
        # It is system-wide and does not identify the storage device or service.
        pressure = (resources.get("io_pressure") or {}).get("full", {}).get("avg60")
        key = STATUS + ":high:io_pressure"
        if pressure is not None and pressure >= 20:
            count = await cache.incr(key)
            await cache.expire(key, 1200)
            if count >= 3:
                codes.append("io_pressure")
                issues.append(f"ضغط إدخال وإخراج القرص مستمر ({pressure:.1f}% خلال دقيقة، على مستوى النظام)")
        else:
            await cache.delete(key)
        current = json.dumps(codes)
        previous = await cache.get(STATUS + ":notified")
        if issues and current != previous:
            if policy["enabled"] and await monitoring.deliver(policy, "ABOODVIDEO\n" + "\n".join(issues)):
                await cache.set(STATUS + ":notified", current, ex=3600)
        elif not issues:
            await cache.delete(STATUS + ":notified")
        await cache.set(STATUS, json.dumps({"checked_at": datetime.now(timezone.utc).isoformat(),
            "resources": resources, "issues": issues}), ex=1200)
        await daily_report.save_previous_day(cache, get_db_context, disk)
    finally:
        await cache.eval("if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end",
                         1, lock, token)


async def run():
    while True:
        try:
            from app.services.quality_schedule import execute_due
            async with get_db_context() as db:
                await execute_due(db)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Quality schedule failed: %s", type(exc).__name__)
        try:
            await sample()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Operations sample failed: %s", type(exc).__name__)
        await asyncio.sleep(60)
