import asyncio
from types import SimpleNamespace
from uuid import uuid4
from fastapi import HTTPException
from app.api.v1.playback import _enforce_quality

class FakeDB:
    async def get(self, *_args, **_kwargs):
        return None
    async def scalar(self, *_args, **_kwargs):
        return SimpleNamespace(is_vip_only=True, quality_label="720p", video_codec="h264")

ctx = {
    "video": SimpleNamespace(id=uuid4()),
    "session": {"max_quality_rank":"2160", "allowed_qualities":"[\"360p\",\"720p\",\"1080p\",\"2160p\"]"},
    "principal": {"plan":"vip"},
}
async def expect_forbidden(path):
    try:
        await _enforce_quality(ctx, path, "rollback-probe", FakeDB())
    except HTTPException as exc:
        assert exc.status_code == 403, exc.status_code
        return
    raise AssertionError(f"rollback image authorized protected path: {path}")
async def main():
    await expect_forbidden("2160p/seg_000.ts")
    await expect_forbidden("720p/seg_000.ts")
    await expect_forbidden("source.mp4")
    print("rollback 4K, VIP-only HLS, and direct source guards: 403, 403, 403")
asyncio.run(main())
