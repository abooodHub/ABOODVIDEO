from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.config import settings
from app.services.quality_integrity import inspect_quality, scan_page
from app.services.drive_service import get_video_quality


def test_deep_check_detects_unsampled_corruption(tmp_path, monkeypatch):
    video, generation = uuid4(), uuid4()
    monkeypatch.setattr(settings, "STORAGE_VIDEOS_PATH", str(tmp_path))
    folder = tmp_path / str(video) / "generations" / str(generation) / "720p"
    folder.mkdir(parents=True)
    names = [f"seg_{i}.ts" for i in range(5)]
    (folder / "index.m3u8").write_text("#EXTM3U\n" + "".join(
        f"#EXTINF:6,\n{name}\n" for name in names) + "#EXT-X-ENDLIST\n")
    for name in names:
        (folder / name).write_bytes((b"\x47" + bytes(187)) * 2)
    (folder / names[1]).write_bytes(b"invalid")
    playlist = f"generations/{generation}/720p/index.m3u8"
    assert inspect_quality(video, generation, "720p", playlist)["status"] == "ok"
    assert inspect_quality(video, generation, "720p", playlist, deep=True)["reason"] == "segment_invalid"


def test_library_uses_ready_quality_before_source():
    video = SimpleNamespace(source_resolution_height=2160, renditions=[
        SimpleNamespace(quality_label="2160p", is_ready=False),
        SimpleNamespace(quality_label="480p", is_ready=True)])
    assert get_video_quality(video) == "480p"


@pytest.mark.asyncio
async def test_ready_video_without_renditions_is_reported():
    video = SimpleNamespace(id=uuid4(), title="Test", active_generation_id=uuid4())
    class Result:
        def __init__(self, rows): self.rows = rows
        def all(self): return self.rows
    class DB:
        def __init__(self): self.results = iter([[video], [], [], []])
        async def scalars(self, query): return Result(next(self.results))
    page = await scan_page(DB())
    assert page["counts"]["missing"] == 1
    assert page["issues"][0]["reason"] == "no_ready_quality"


@pytest.mark.asyncio
async def test_drive_trash_and_restore_record_audit(db_session, test_user):
    from sqlalchemy import select, delete
    from app.models.audit import AuditLog
    from app.models.video import Video, VideoStatus
    from app.services.drive_service import DriveService
    video = Video(id=uuid4(), user_id=test_user.id, title="Audit fixture",
                  source_filename="test.mp4", status=VideoStatus.READY)
    db_session.add(video)
    await db_session.commit()
    items = [{"id": str(video.id), "type": "video"}]
    try:
        await DriveService.trash_items(db_session, items, test_user.id, actor_id=test_user.id)
        await DriveService.restore_items(db_session, items, test_user.id, actor_id=test_user.id)
        events = (await db_session.scalars(select(AuditLog).where(
            AuditLog.target_id == str(video.id), AuditLog.user_id == test_user.id))).all()
        assert {e.action for e in events} == {"DRIVE_TRASHED", "DRIVE_RESTORED"}
        assert all(e.metadata_json["count"] == 1 for e in events)
    finally:
        await db_session.execute(delete(AuditLog).where(AuditLog.target_id == str(video.id)))
        await db_session.delete(video)
        await db_session.commit()


def test_managed_encrypted_segments_are_checked(tmp_path, monkeypatch):
    from app.services import hls_crypto
    from app.services.quality_restore import encrypt_segments
    video, generation = uuid4(), uuid4()
    monkeypatch.setattr(settings, "STORAGE_VIDEOS_PATH", str(tmp_path))
    key = bytes(range(16))
    monkeypatch.setattr(hls_crypto, "get_generation_key", lambda *_: key)
    root = tmp_path / str(video) / "generations" / str(generation)
    folder = root / "720p"
    folder.mkdir(parents=True)
    (root / hls_crypto.ENCRYPTION_META_FILENAME).write_text("{}")
    (folder / "index.m3u8").write_text('#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:6,\nseg.ts\n#EXT-X-ENDLIST\n')
    (folder / "seg.ts").write_bytes((b"\x47" + bytes(187)) * 2)
    encrypt_segments(folder, ["seg.ts"], key)
    playlist = f"generations/{generation}/720p/index.m3u8"
    assert inspect_quality(video, generation, "720p", playlist, deep=True)["status"] == "ok"
    monkeypatch.setattr(hls_crypto, "get_generation_key", lambda *_: None)
    assert inspect_quality(video, generation, "720p", playlist)["reason"] == "encrypted_key_unavailable"


def test_deep_vod_sequence_rejects_duplicate_and_invalid_durations():
    from app.services.quality_integrity import valid_vod_sequence
    def playlist(*lines):
        return ["#EXTM3U", *lines, "#EXT-X-ENDLIST"]
    assert valid_vod_sequence(playlist("#EXTINF:6,", "a.ts", "#EXTINF:5,", "b.ts"))
    assert not valid_vod_sequence(playlist("#EXTINF:6,", "a.ts", "#EXTINF:5,", "a.ts"))
    assert not valid_vod_sequence(playlist("#EXTINF:nan,", "a.ts"))
    assert not valid_vod_sequence(playlist("#EXTINF:6,"))
