"""Daily filesystem observations in the cache. Forecasts require real history."""
import json
from statistics import median
from datetime import datetime, timedelta, timezone

KEY = "storage:daily-samples:v1"


async def observe(cache, used, total, now=None):
    now = now or datetime.now(timezone.utc)
    day = now.date().isoformat()
    await cache.hset(KEY, day, json.dumps({"used": used, "total": total}))
    cutoff = (now.date() - timedelta(days=90)).isoformat()
    old = [key for key in (await cache.hkeys(KEY)) if key < cutoff]
    if old:
        await cache.hdel(KEY, *old)
    await cache.expire(KEY, 91 * 86400)


def forecast(raw, free, total, now=None):
    now = now or datetime.now(timezone.utc)
    samples = []
    for day, value in sorted(raw.items()):
        try:
            date = datetime.strptime(day, "%Y-%m-%d").date()
            item = json.loads(value)
            used = int(item["used"])
            if item["total"] == total and 0 <= used <= total and now.date() - timedelta(days=90) <= date <= now.date():
                samples.append({"day": day, "used": used})
        except (ValueError, TypeError, KeyError):
            continue
    result = {"samples": samples, "growth_bytes_per_day": None, "days_remaining": None, "estimated_date": None}
    if len(samples) < 3:
        return result
    # Median of pairwise daily slopes reduces the effect of a single unusual
    # observation. Only the last 90 days are retained above.
    points = [(datetime.fromisoformat(s["day"]).date(), s["used"]) for s in samples]
    slopes = [(used_b - used_a) / (day_b - day_a).days
              for i, (day_a, used_a) in enumerate(points)
              for day_b, used_b in points[i + 1:] if day_b > day_a]
    if not slopes or (points[-1][0] - points[0][0]).days < 2:
        return result
    growth = median(slopes)
    result["growth_bytes_per_day"] = round(growth)
    if growth > 0:
        remaining = free / growth
        result["days_remaining"] = round(remaining, 1)
        if remaining <= 3650:
            result["estimated_date"] = (now + timedelta(days=remaining)).date().isoformat()
    return result
