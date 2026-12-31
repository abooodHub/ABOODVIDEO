"""Privacy-preserving playback watermark and account-sharing signals."""
import hashlib
import hmac
import json
import time
from redis.exceptions import RedisError
from sqlalchemy import select
from app.core.config import settings
from app.core.logging import get_logger
from app.models.setting import SystemSetting

logger = get_logger("viewer_protection")
POLICY_KEY = "viewer_protection_policy"
DEFAULT_POLICY = {"watermark": False, "sharing_alerts": True, "device_threshold": 5, "segment_pacing": True}


async def get_policy(db):
    row = await db.get(SystemSetting, POLICY_KEY)
    if not row:
        return dict(DEFAULT_POLICY)
    try:
        return {**DEFAULT_POLICY, **json.loads(row.value)}
    except (ValueError, TypeError):
        return dict(DEFAULT_POLICY)


def pseudonym(domain, value):
    return hmac.new(settings.SECRET_KEY.encode(), (domain + ":" + value).encode(), hashlib.sha256).hexdigest()


def viewer_mark(identity):
    return "ABV · " + pseudonym("viewer-watermark-v1", identity)[:12].upper()


async def observe_device(redis, user_id, ip, agent, threshold):
    if not user_id:
        return
    now = int(time.time())
    fingerprint = pseudonym("viewer-device-v1", ip + "|" + agent[:256])[:32]
    key = "security:devices:" + str(user_id)
    try:
        await redis.eval("""
            redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1] - 86400)
            redis.call('ZADD', KEYS[1], ARGV[1], ARGV[2])
            redis.call('EXPIRE', KEYS[1], 86400)
            local count = redis.call('ZCARD', KEYS[1])
            if count >= tonumber(ARGV[3]) and redis.call('SET', KEYS[2], '1', 'NX', 'EX', 3600) then
                local event = cjson.encode({user_id=ARGV[4], count=count, at=tonumber(ARGV[1])})
                redis.call('LPUSH', KEYS[3], event)
                redis.call('LTRIM', KEYS[3], 0, 499)
                redis.call('EXPIRE', KEYS[3], 604800)
            end
            return count
        """, 3, key, key + ":alert", "security:sharing-alerts", now, fingerprint, threshold, str(user_id))
    except RedisError:
        logger.warning("Playback device observation unavailable")
