import asyncio
import os
from urllib.parse import urlsplit
import uuid

import pytest
from fastapi import HTTPException
from redis.asyncio import Redis

from app.services import upload_admission as admission


def test_redis_admission_scripts(monkeypatch):
    url = os.environ.get("ABOODVIDEO_TEST_DRAIN_REDIS_URL")
    if not url:
        pytest.skip("isolated Redis not configured")
    parsed = urlsplit(url)
    if parsed.hostname not in ("localhost", "127.0.0.1") or parsed.port not in (16379, 26379, 36379):
        pytest.fail("refusing non-test Redis")
    prefix = "test:abv:" + uuid.uuid4().hex
    monkeypatch.setattr(admission, "DRAIN", prefix + ":drain")
    monkeypatch.setattr(admission, "LEASES", prefix + ":leases")

    async def scenario():
        cache = Redis.from_url(url, decode_responses=True)
        try:
            async with admission.admitted_initialization(cache):
                assert await cache.eval(admission.COUNT, 1, admission.LEASES) == 1
                await cache.set(admission.DRAIN, "owner", ex=60)
                with pytest.raises(HTTPException) as error:
                    async with admission.admitted_initialization(cache):
                        pytest.fail("admitted during drain")
                assert error.value.status_code == 503
            assert await cache.eval(admission.COUNT, 1, admission.LEASES) == 0
            assert not await cache.eval(admission.RELEASE_DRAIN, 1, admission.DRAIN, "other")
            assert await cache.eval(admission.RELEASE_DRAIN, 1, admission.DRAIN, "owner")
        finally:
            await cache.delete(admission.DRAIN, admission.LEASES)
            await cache.aclose()
    asyncio.run(scenario())
