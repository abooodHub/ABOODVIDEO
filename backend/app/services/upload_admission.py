"""Coordinate new upload initialization with an operator-initiated drain.

Existing chunk, status and finalize endpoints remain available during a drain.
Redis serializes admission and drain activation across API instances.
"""
import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import uuid

from fastapi import HTTPException
from redis.exceptions import RedisError

log = logging.getLogger(__name__)
DRAIN = "uploads:admission:drain:v1"
LEASES = "uploads:admission:initializing:v1"
LEASE_SECONDS = 600

# Redis TIME avoids relying on synchronized clocks across API instances.
ACQUIRE = """
if redis.call('exists', KEYS[1]) == 1 then return 0 end
local t = redis.call('time')
redis.call('zadd', KEYS[2], t[1] + tonumber(ARGV[2]), ARGV[1])
return 1
"""
RENEW = """
if not redis.call('zscore', KEYS[1], ARGV[1]) then return 0 end
local t = redis.call('time')
redis.call('zadd', KEYS[1], t[1] + tonumber(ARGV[2]), ARGV[1])
return 1
"""
COUNT = """
local t = redis.call('time')
redis.call('zremrangebyscore', KEYS[1], '-inf', t[1])
return redis.call('zcard', KEYS[1])
"""
RELEASE_DRAIN = """
if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) end
return 0
"""


@asynccontextmanager
async def admitted_initialization(cache):
    token = uuid.uuid4().hex
    try:
        admitted = await cache.eval(ACQUIRE, 2, DRAIN, LEASES, token, LEASE_SECONDS)
    except RedisError as exc:
        raise HTTPException(503, "تعذر التحقق من قبول الرفع مؤقتًا", headers={"Retry-After": "15"}) from exc
    if not admitted:
        raise HTTPException(503, "الرفع الجديد متوقف مؤقتًا للصيانة", headers={"Retry-After": "30"})

    async def renew():
        while True:
            await asyncio.sleep(LEASE_SECONDS / 3)
            try:
                if not await cache.eval(RENEW, 1, LEASES, token, LEASE_SECONDS):
                    log.warning("Upload initialization lease lost")
                    return
            except RedisError:
                log.warning("Upload initialization lease renewal failed")

    task = asyncio.create_task(renew())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        try:
            await cache.zrem(LEASES, token)
        except RedisError:
            log.warning("Upload initialization lease release failed")


async def upload_admission():
    from app.core.redis import get_cache_client
    async with admitted_initialization(get_cache_client()):
        yield
