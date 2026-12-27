import json
import math
import shutil
import subprocess
import os
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.playback_previews import generate_playback_previews, preview_layout
from app.services.transcode_queue import TRANSCODE_FUNCTION, enqueue_transcode, order_transcode_queue, update_queued_priority


@pytest.mark.parametrize("duration", [10, 60, 640, 3600, 86400])
def test_preview_layout_is_bounded(duration):
    layout = preview_layout(duration)
    assert 1 <= layout["count"] <= 64
    assert layout["interval"] >= 10
    assert layout["count"] == math.ceil(duration / layout["interval"])


@pytest.mark.parametrize("duration", [0, -1, 9, float("inf"), float("nan")])
def test_invalid_preview_duration(duration):
    assert preview_layout(duration) is None


def test_preview_failure_is_optional(tmp_path):
    with patch("app.services.playback_previews.subprocess.run", side_effect=OSError):
        assert not generate_playback_previews(tmp_path / "missing", 30, tmp_path)
    assert not (tmp_path / "preview.json").exists()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg unavailable")
def test_preview_sprite_from_synthetic_video(tmp_path):
    source = tmp_path / "source.mp4"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
        "color=c=blue:s=320x180:r=10", "-t", "12", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(source),
    ], check=True, timeout=30)
    assert generate_playback_previews(source, 12, tmp_path)
    manifest = json.loads((tmp_path / "preview.json").read_text())
    assert manifest["count"] == 2
    assert (tmp_path / "preview.webp").stat().st_size > 0


def test_queue_orders_priorities_and_preserves_package_positions():
    pipe = MagicMock()
    pipe.__enter__.return_value = pipe
    pipe.lrange.return_value = [b"a", b"pkg", b"b", b"c"]
    queue = SimpleNamespace(key="rq:queue:transcode", connection=MagicMock())
    queue.connection.pipeline.return_value = pipe
    jobs = [
        SimpleNamespace(func_name=TRANSCODE_FUNCTION, meta={"abv_priority": 0}),
        SimpleNamespace(func_name="package.verify", meta={}),
        SimpleNamespace(func_name=TRANSCODE_FUNCTION, meta={"abv_priority": 9}),
        SimpleNamespace(func_name=TRANSCODE_FUNCTION, meta={"abv_priority": 9}),
    ]
    with patch("app.services.transcode_queue.Job.fetch_many", return_value=jobs):
        order_transcode_queue(queue)
    pipe.rpush.assert_called_once_with(queue.key, b"b", b"pkg", b"c", b"a")
    pipe.execute.assert_called_once()


def test_real_queue_priority_roundtrip():
    import redis
    from rq import Queue

    connection = redis.Redis.from_url(os.environ["ABOODVIDEO_TEST_REDIS_QUEUE_URL"])
    queue = Queue("test-priority-" + uuid.uuid4().hex, connection=connection)
    try:
        first = enqueue_transcode(queue, "first", 0, 60)
        second = enqueue_transcode(queue, "second", 8, 60)
        third = enqueue_transcode(queue, "third", 4, 60)
        assert queue.get_job_ids() == [second.id, third.id, first.id]
        assert update_queued_priority(queue, "first", 10)
        assert queue.get_job_ids() == [first.id, second.id, third.id]
    finally:
        queue.empty()
        for job in (locals().get("first"), locals().get("second"), locals().get("third")):
            if job:
                job.delete()
        connection.close()
