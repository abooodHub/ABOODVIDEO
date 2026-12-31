from pathlib import Path
from uuid import uuid4

import pytest

from app.services.video_media_cleanup import owned_media_paths, remove_local_media


@pytest.fixture
def media(tmp_path):
    videos = tmp_path / "videos"
    uploads = tmp_path / "uploads"
    videos.mkdir()
    uploads.mkdir()
    return dict(videos_root=videos, uploads_root=uploads, storage_root=tmp_path)


def test_delete_removes_only_selected_video_and_source(media):
    selected, other = uuid4(), uuid4()
    directory = media["videos_root"] / str(selected)
    for quality in ("360p", "1080p"):
        folder = directory / "generations" / str(uuid4()) / quality
        folder.mkdir(parents=True)
        (folder / "index.m3u8").write_bytes(b"#EXTM3U")
        (folder / "segment.ts").write_bytes(b"x" * 1024 * 1024)
    source = media["uploads_root"] / str(selected) / "source.mp4"
    source.parent.mkdir()
    source.write_bytes(b"y" * 1024 * 1024)
    untouched = media["videos_root"] / str(other) / "keep.ts"
    untouched.parent.mkdir()
    untouched.write_bytes(b"keep")
    remove_local_media(selected, str(source), **media)
    assert not directory.exists()
    assert not source.exists()
    assert untouched.read_bytes() == b"keep"
    remove_local_media(selected, str(source), **media)  # retry is safe


def test_rejects_another_video_or_shared_source(media):
    selected, other = uuid4(), uuid4()
    source = media["uploads_root"] / str(other) / "source.mp4"
    source.parent.mkdir()
    source.write_bytes(b"keep")
    with pytest.raises(ValueError, match="not owned"):
        remove_local_media(selected, str(source), **media)
    assert source.read_bytes() == b"keep"
    with pytest.raises(ValueError):
        owned_media_paths(selected, str(media["storage_root"] / "shared.mp4"), **media)


def test_storage_unavailable_preserves_source(media):
    selected = uuid4()
    source = media["uploads_root"] / str(selected) / "source.mp4"
    source.parent.mkdir()
    source.write_bytes(b"keep")
    missing = dict(media, videos_root=media["videos_root"] / "missing")
    with pytest.raises(OSError):
        remove_local_media(selected, str(source), **missing)
    assert source.read_bytes() == b"keep"
