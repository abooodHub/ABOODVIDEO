"""Bounded periodic local integrity review using the existing notification policy."""
import asyncio
import hashlib
import json
import logging
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone

from app.core.database import get_db_context
from app.core.redis import get_cache_client
from app.services import monitoring
from app.services.quality_integrity import scan_page

log = logging.getLogger(__name__)
PREFIX = "monitor:quality:v1:"


async def check_page():
    cache = get_cache_client()
    token = str(uuid.uuid4())
    if not await cache.set(PREFIX + "tick", token, nx=True, ex=290):
        return
    if not await cache.set(PREFIX + "lock", token, nx=True, ex=240):
        return
    try:
        cursor = await cache.get(PREFIX + "cursor")
        if cursor and not await cache.get(PREFIX + "sweep"):
            # Start a full sweep when upgrading from the page-only monitor.
            cursor = None
        async with get_db_context() as db:
            page = await scan_page(db, uuid.UUID(cursor) if cursor else None, 10)
            policy = await monitoring.policy(db)
        by_video = defaultdict(list)
        for issue in page["issues"]:
            if issue["status"] in ("missing", "invalid"):
                by_video[issue["video_id"]].append((issue["kind"], issue["quality"], issue["reason"]))
        changed = {}
        for video_id in page["video_ids"]:
            key = PREFIX + "notified:" + video_id
            issues = sorted(by_video.get(video_id, []))
            if not issues:
                await cache.delete(key)
                continue
            signature = hashlib.sha256(json.dumps(issues).encode()).hexdigest()
            if await cache.get(key) != signature:
                changed[key] = signature
        if changed and policy["enabled"]:
            count = sum(len(by_video[k.rsplit(":", 1)[1]]) for k in changed)
            if await monitoring.deliver(policy, f"ABOODVIDEO - فحص الملفات: {count} مشكلة في {len(changed)} حلقة. راجع فحص سلامة المكتبة."):
                for key, signature in changed.items():
                    await cache.set(key, signature, ex=30 * 86400)
        now = datetime.now(timezone.utc).isoformat()
        raw = await cache.get(PREFIX + "sweep") if cursor else None
        sweep = json.loads(raw) if raw else {"started_at": now, "videos": 0,
            "counts": {"ok": 0, "missing": 0, "invalid": 0, "unknown": 0}, "reasons": {}}
        sweep["videos"] += page["videos"]
        for key, value in page["counts"].items():
            sweep["counts"][key] += value
        reasons = Counter(sweep["reasons"])
        reasons.update(issue["reason"] for issue in page["issues"])
        sweep["reasons"] = dict(reasons)
        sweep["updated_at"] = now
        sweep["complete"] = not bool(page["next"])
        if page["next"]:
            await cache.set(PREFIX + "sweep", json.dumps(sweep), ex=30 * 86400)
            await cache.set(PREFIX + "cursor", page["next"], ex=30 * 86400)
        else:
            await cache.set(PREFIX + "last-complete", json.dumps(sweep))
            await cache.delete(PREFIX + "cursor", PREFIX + "sweep")
        await cache.set(PREFIX + "status", json.dumps({"checked_at": now,
            "videos_checked": page["videos"], "missing": page["counts"]["missing"],
            "invalid": page["counts"]["invalid"], "unknown": page["counts"]["unknown"],
            "sweep_complete": sweep["complete"]}), ex=86400)
    finally:
        await cache.eval("if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end",
                         1, PREFIX + "lock", token)


async def run():
    await asyncio.sleep(60)
    while True:
        try:
            await check_page()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Quality monitor check failed: %s", type(exc).__name__)
        await asyncio.sleep(300)
