"""Regression tests for admin library thumbnails, independent of stored media."""
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.api.v1 import admin_videos as videos


@pytest.mark.asyncio
async def test_thumbnail_does_not_replace_original_or_resize_missing_posters(tmp_path, monkeypatch):
    monkeypatch.setattr(videos.settings, "STORAGE_VIDEOS_PATH", str(tmp_path))
    record = SimpleNamespace(id=uuid4(), status=videos.VideoStatus.READY, active_generation_id=uuid4())
    db = AsyncMock()
    db.get.return_value = record
    poster = tmp_path / str(record.id) / "generations" / str(record.active_generation_id) / "poster.webp"
    missing = await videos.get_admin_video_poster(record.id, db, thumbnail=True)
    assert missing.media_type == "image/svg+xml"
    poster.parent.mkdir(parents=True)
    poster.write_bytes(b"original")
    original = await videos.get_admin_video_poster(record.id, db)
    assert Path(original.path) == poster
    assert original.media_type == "image/webp"

    def unavailable(*args):
        raise FileNotFoundError

    monkeypatch.setattr(videos, "_library_preview", unavailable)
    fallback = await videos.get_admin_video_poster(record.id, db, thumbnail=True)
    assert Path(fallback.path) == poster
    assert poster.read_bytes() == b"original"


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required")
def test_preview_dimensions_and_generation_cache(tmp_path):
    poster = tmp_path / "poster.webp"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=1280x720",
        "-frames:v", "1", str(poster),
    ], check=True)
    original = poster.read_bytes()
    stamp = poster.stat().st_mtime_ns
    image = videos._library_preview(poster, stamp)
    assert videos._library_preview(poster, stamp) is image
    assert videos._library_preview(poster, stamp + 1) is not image
    dimensions = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "stream=width,height",
        "-of", "csv=p=0", "pipe:0",
    ], input=image)
    assert dimensions.strip() == b"480,270"
    assert poster.read_bytes() == original
