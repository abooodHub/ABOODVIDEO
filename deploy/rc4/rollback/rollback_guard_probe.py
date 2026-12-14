import asyncio
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from app.api.v1.playback import _enforce_quality, _filter_master_variants


class FakeDB:
    def __init__(self, vip_only=False):
        self.vip_only = vip_only

    async def get(self, *_args, **_kwargs):
        return None

    async def scalar(self, *_args, **_kwargs):
        return SimpleNamespace(is_vip_only=self.vip_only, quality_label="720p", video_codec="h264")


ctx = {
    "video": SimpleNamespace(id=uuid4()),
    "session": {"max_quality_rank": "2160", "allowed_qualities": '["360p","720p","1080p","2160p"]'},
    "principal": {"plan": "vip"},
}


async def expect_forbidden(path, db=None):
    try:
        await _enforce_quality(ctx, path, "rollback-probe", db or FakeDB())
    except HTTPException as exc:
        assert exc.status_code == 403, exc.status_code
        return
    raise AssertionError(f"rollback image authorized paid path: {path}")


async def main():
    await expect_forbidden("1080p/seg_000.ts")
    await expect_forbidden("2160p/seg_000.ts")
    await expect_forbidden("720p/seg_000.ts", FakeDB(vip_only=True))
    await expect_forbidden("source.mp4")
    master = "#EXTM3U\n#EXT-X-STREAM-INF:RESOLUTION=1280x720\n720p/index.m3u8\n#EXT-X-STREAM-INF:RESOLUTION=1920x1080\n1080p/index.m3u8\n#EXT-X-STREAM-INF:RESOLUTION=3840x2160\n2160p/index.m3u8\n"
    filtered = _filter_master_variants(master, 720, set())
    assert "720p/index.m3u8" in filtered
    assert "1080p/index.m3u8" not in filtered and "2160p/index.m3u8" not in filtered
    print("rollback guards: 1080p/4K/VIP-only/source=403; master is capped at 720p")


asyncio.run(main())
