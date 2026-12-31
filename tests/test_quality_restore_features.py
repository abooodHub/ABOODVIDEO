"""Local fixtures for quality inspection and repeatable Studio archives."""
from uuid import uuid4
import hashlib
import threading

import httpx

from app.services.quality_integrity import inspect_quality, inspect_subtitle
from app.core.config import settings
from studio.core.quality_restore import make_archive, scan, finalize_restore
from app.api.v1.studio_quality_restore import digest


def test_local_integrity_reports_missing_segments(tmp_path, monkeypatch):
    video, generation = uuid4(), uuid4()
    monkeypatch.setattr(settings, "STORAGE_VIDEOS_PATH", str(tmp_path))
    folder = tmp_path / str(video) / "generations" / str(generation) / "720p"
    folder.mkdir(parents=True)
    (folder / "index.m3u8").write_text("#EXTM3U\n#EXTINF:6,\nseg_001.ts\n#EXT-X-ENDLIST\n")
    playlist = f"generations/{generation}/720p/index.m3u8"
    assert inspect_quality(video, generation, "720p", playlist)["status"] == "missing"
    (folder / "seg_001.ts").write_bytes(b"corrupted")
    assert inspect_quality(video, generation, "720p", playlist)["reason"] == "segment_invalid"
    (folder / "seg_001.ts").write_bytes((b"\x47" + bytes(187)) * 2)
    assert inspect_quality(video, generation, "720p", playlist)["status"] == "ok"
    assert inspect_quality(video, generation, "720p", "../../index.m3u8")["status"] == "unknown"


def test_studio_archive_is_repeatable_and_scan_rejects_missing_segments(tmp_path):
    folder = tmp_path / "Episode 001" / "720p"
    folder.mkdir(parents=True)
    index = folder / "index.m3u8"
    index.write_text("#EXTM3U\n#EXTINF:6,\nseg_001.ts\n#EXT-X-ENDLIST\n")
    assert not scan(tmp_path)
    segment = folder / "seg_001.ts"
    segment.write_bytes(b"sample")
    groups = scan(tmp_path)
    files = next(iter(groups.values()))["720p"]
    a = make_archive(files, tmp_path / "a.zip")
    b = make_archive(files, tmp_path / "b.zip")
    assert a == b


def test_browser_chunk_digest_matches_server(tmp_path):
    data = b"a" * (16 * 1024 * 1024) + b"tail"
    path = tmp_path / "archive.zip"
    path.write_bytes(data)
    pieces = b"".join(hashlib.sha256(data[i:i+16*1024*1024]).digest()
                      for i in range(0, len(data), 16*1024*1024))
    assert digest(path, "chunk16-v1") == hashlib.sha256(pieces).hexdigest()
    assert digest(path) == hashlib.sha256(data).hexdigest()


def test_restore_finalize_recovers_lost_ack():
    def handle(request):
        if request.method == "POST":
            raise httpx.ReadTimeout("lost acknowledgement", request=request)
        return httpx.Response(200, json={"state": "complete"})
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        assert finalize_restore(client, "https://test/session", {}, threading.Event())


def test_subtitle_integrity_checks_managed_files(tmp_path, monkeypatch):
    video = uuid4()
    monkeypatch.setattr(settings, "STORAGE_BASE_PATH", str(tmp_path))
    monkeypatch.setattr(settings, "STORAGE_VIDEOS_PATH", str(tmp_path / "videos"))
    folder = tmp_path / "videos" / str(video) / "subtitles"
    folder.mkdir(parents=True)
    (folder / "source.srt").write_text("sample")
    source = f"videos/{video}/subtitles/source.srt"
    vtt = f"videos/{video}/subtitles/output.vtt"
    assert inspect_subtitle(video, source, vtt, "srt", True)["status"] == "missing"
    (folder / "output.vtt").write_text("WEBVTT\n")
    assert inspect_subtitle(video, source, vtt, "srt", True)["status"] == "ok"
