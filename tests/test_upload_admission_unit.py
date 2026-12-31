import asyncio

import pytest
from fastapi import HTTPException

from app.services import upload_admission as admission
from app.ops import upload_drain


class Cache:
    def __init__(self):
        self.drain = None
        self.leases = set()

    async def eval(self, script, count, *args):
        if script == admission.ACQUIRE:
            if self.drain:
                return 0
            self.leases.add(args[2])
            return 1
        if script == admission.COUNT:
            return len(self.leases)
        if script == admission.RELEASE_DRAIN:
            if self.drain == args[1]:
                self.drain = None
                return 1
            return 0
        raise AssertionError("unexpected script")

    async def zrem(self, key, token):
        self.leases.discard(token)

    async def get(self, key):
        return self.drain


def test_drain_blocks_new_initialization_and_releases_existing_lease():
    async def scenario():
        cache = Cache()
        async with admission.admitted_initialization(cache):
            assert len(cache.leases) == 1
            cache.drain = "operator"
            with pytest.raises(HTTPException) as error:
                async with admission.admitted_initialization(cache):
                    pytest.fail("admitted during drain")
            assert error.value.status_code == 503
        assert not cache.leases
        assert not await cache.eval(admission.RELEASE_DRAIN, 1, admission.DRAIN, "other")
        assert await cache.eval(admission.RELEASE_DRAIN, 1, admission.DRAIN, "operator")
    asyncio.run(scenario())


def test_wait_requires_ownership_and_no_active_work(monkeypatch):
    async def busy():
        return {"uploads": 1}
    monkeypatch.setattr(upload_drain, "active_work", busy)
    cache = Cache()
    cache.drain = "operator"
    assert asyncio.run(upload_drain.wait_idle(cache, "operator", 0))["state"] == "busy"
    with pytest.raises(RuntimeError):
        asyncio.run(upload_drain.wait_idle(cache, "other", 0))
    async def idle():
        return {"uploads": 0}
    monkeypatch.setattr(upload_drain, "active_work", idle)
    cache.leases.add("in-flight")
    assert asyncio.run(upload_drain.wait_idle(cache, "operator", 0))["state"] == "busy"
    cache.leases.clear()
    assert asyncio.run(upload_drain.wait_idle(cache, "operator", 0))["state"] == "drained"
