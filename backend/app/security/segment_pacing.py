"""Bound burst fetching of viewer HLS segments without changing video files."""
import hashlib
import math

from fastapi import HTTPException
from redis.exceptions import RedisError

from app.core.config import settings
from app.security.viewer_protection import get_policy

POLICY_CACHE_KEY = "playback:segment-pacing:policy"
BURST = 30

# Redis time keeps the bucket consistent across API instances.
BUCKET = """
local now = redis.call('TIME')
local t = tonumber(now[1]) + tonumber(now[2]) / 1000000
local cap = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local old = redis.call('HMGET', KEYS[1], 'tokens', 'time')
local tokens = cap
if old[1] and old[2] then
    tokens = math.min(cap, tonumber(old[1]) + math.max(0, t - tonumber(old[2])) * rate)
end
local retry = 0
if tokens >= 1 then
    tokens = tokens - 1
else
    retry = math.ceil((1 - tokens) / rate)
end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'time', t)
redis.call('EXPIRE', KEYS[1], math.ceil(cap / rate) + 60)
return retry
"""


async def enforce_segment_pacing(db, redis, session_id: str) -> None:
    """Allow a buffer and twice-real-time refill per viewer session."""
    try:
        cached = await redis.get(POLICY_CACHE_KEY)
        if cached is None:
            enabled = (await get_policy(db)).get("segment_pacing", True) is True
            await redis.set(POLICY_CACHE_KEY, "1" if enabled else "0", ex=15)
        else:
            enabled = cached in ("1", b"1")
        if not enabled:
            return
        duration = max(1, settings.HLS_SEGMENT_DURATION_SECONDS)
        key = "playback:segment-pacing:" + hashlib.sha256(session_id.encode()).hexdigest()
        retry = int(await redis.eval(BUCKET, 1, key, BURST, 2 / duration))
    except RedisError as exc:
        raise HTTPException(503, "Playback protection temporarily unavailable",
                            headers={"Retry-After": "2"}) from exc
    if retry:
        raise HTTPException(429, "Playback segment rate exceeded",
                            headers={"Retry-After": str(max(1, math.ceil(retry))),
                                     "Cache-Control": "no-store"})
