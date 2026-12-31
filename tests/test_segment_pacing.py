import asyncio
import hashlib
import uuid

import pytest
from fastapi import HTTPException
from redis.exceptions import RedisError
from redis.asyncio import Redis

from app.core.config import settings
from app.security import segment_pacing as pacing


def test_viewer_segment_buffer_and_policy(monkeypatch):
    async def scenario():
        redis = Redis.from_url(settings.REDIS_SESSION_URL, decode_responses=True)
        sid = uuid.uuid4().hex
        key = "playback:segment-pacing:" + hashlib.sha256(sid.encode()).hexdigest()
        async def policy(_):
            return {"segment_pacing": True}
        monkeypatch.setattr(pacing, "get_policy", policy)
        monkeypatch.setattr(settings, "HLS_SEGMENT_DURATION_SECONDS", 60)
        try:
            await redis.delete(pacing.POLICY_CACHE_KEY)
            for _ in range(pacing.BURST):
                await pacing.enforce_segment_pacing(None, redis, sid)
            with pytest.raises(HTTPException) as error:
                await pacing.enforce_segment_pacing(None, redis, sid)
            assert error.value.status_code == 429
            assert int(error.value.headers["Retry-After"]) >= 1
            await redis.set(pacing.POLICY_CACHE_KEY, "0", ex=15)
            await pacing.enforce_segment_pacing(None, redis, sid)
        finally:
            await redis.delete(key, pacing.POLICY_CACHE_KEY)
            await redis.aclose()
    asyncio.run(scenario())


def test_pacing_store_unavailable():
    class Unavailable:
        async def get(self, key):
            raise RedisError()
    with pytest.raises(HTTPException) as error:
        asyncio.run(pacing.enforce_segment_pacing(None, Unavailable(), "test"))
    assert error.value.status_code == 503


def test_media_delivery_applies_pacing_only_to_viewers(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    from app.api.v1 import playback

    async def scenario():
        calls = []
        session = {"authorization_type": "share"}
        async def authorize(*_):
            return {"session": session, "video": object(),
                    "authz_snapshot": {"transfer_policy": {"playback_kbps": 1}}}
        async def quality(*_):
            pass
        async def pace(*args):
            calls.append(args[-1])
        async def resolve(*_):
            return Path("segment.ts"), "/internal/segment.ts"
        monkeypatch.setattr(playback, "_authorize_session", authorize)
        monkeypatch.setattr(playback, "_enforce_quality", quality)
        monkeypatch.setattr(pacing, "enforce_segment_pacing", pace)
        monkeypatch.setattr(playback, "_resolve_generation_asset", resolve)
        monkeypatch.setattr(playback, "_media_file_response", lambda *a, **kw: "media")
        request, db, redis = SimpleNamespace(), object(), object()
        assert await playback.session_serve_media("session", "720p/seg.ts", request, db, redis) == "media"
        session["authorization_type"] = "admin"
        assert await playback.session_serve_media("session", "720p/seg.ts", request, db, redis) == "media"
        assert calls == ["session"]
    asyncio.run(scenario())
