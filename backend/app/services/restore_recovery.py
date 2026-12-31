"""Recover journalled quality restores and expire abandoned upload sessions."""
import asyncio
import json
import logging
import os
import shutil
import time
import uuid
from pathlib import Path

from sqlalchemy import select
from app.core.config import settings
from app.core.database import get_db_context
from app.models.video import Video, VideoRendition
from app.services.quality_settings import QUALITY_ORDER

log = logging.getLogger(__name__)
MARKER = ".abv-quality-restore.json"


def journal_root():
    return Path(settings.STORAGE_TEMP_PATH) / "quality-restore-journal"


def begin(video_id, generation_id, quality, stage, size, actor_id):
    token = uuid.uuid4()
    data = {"token": str(token), "video": str(video_id), "generation": str(generation_id),
            "quality": quality, "stage": stage.name, "size": size, "actor": str(actor_id)}
    root = journal_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    (stage / MARKER).write_text(json.dumps(data), encoding="utf-8")
    tmp = root / (str(token) + ".tmp")
    with tmp.open("x", encoding="utf-8") as stream:
        json.dump(data, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, root / (str(token) + ".json"))
    return data


def finish(data, target):
    try:
        marker = target / MARKER
        if marker.is_file() and not marker.is_symlink() and json.loads(marker.read_text())["token"] == data["token"]:
            marker.unlink()
        (journal_root() / (data["token"] + ".json")).unlink(missing_ok=True)
    except (OSError, ValueError, KeyError):
        log.warning("Quality restore journal cleanup deferred")


async def recover_restores():
    root = journal_root()
    if not root.exists():
        return
    for path in list(root.glob("*.json"))[:100]:
        try:
            if path.is_symlink() or time.time() - path.stat().st_mtime < 600:
                continue
            data = json.loads(path.read_text())
            token = str(uuid.UUID(data["token"]))
            vid, gen = uuid.UUID(data["video"]), uuid.UUID(data["generation"])
            quality = data["quality"]
            if path.name != token + ".json" or quality not in QUALITY_ORDER:
                continue
            directory = Path(settings.STORAGE_VIDEOS_PATH).resolve() / str(vid) / "generations" / str(gen)
            target = directory / quality
            if target.is_symlink() or not target.is_dir():
                # A crash before rename left only the explicitly journalled staging folder.
                stage_name = data.get("stage", "")
                try:
                    if not stage_name.startswith(".restore-"):
                        continue
                    uuid.UUID(stage_name.removeprefix(".restore-"))
                    stage = directory / stage_name
                    marker = stage / MARKER
                    if stage.is_symlink() or marker.is_symlink() or not marker.is_file():
                        continue
                    if json.loads(marker.read_text()) != data:
                        continue
                    await asyncio.to_thread(shutil.rmtree, stage)
                    path.unlink(missing_ok=True)
                except (ValueError, OSError):
                    pass
                continue
            marker = target / MARKER
            if marker.is_symlink() or not marker.is_file():
                # A completed commit may have removed the marker before removing the journal.
                async with get_db_context() as db:
                    row = await db.scalar(select(VideoRendition).where(VideoRendition.video_id == vid,
                        VideoRendition.quality_label == quality))
                    if row and row.is_ready:
                        path.unlink(missing_ok=True)
                continue
            if json.loads(marker.read_text()) != data:
                continue
            from app.services.quality_integrity import inspect_quality
            relative = f"generations/{gen}/{quality}/index.m3u8"
            check = await asyncio.to_thread(inspect_quality, vid, gen, quality, relative)
            if check["status"] != "ok":
                continue
            async with get_db_context() as db:
                video = await db.scalar(select(Video).where(Video.id == vid).with_for_update())
                row = await db.scalar(select(VideoRendition).where(VideoRendition.video_id == vid,
                    VideoRendition.quality_label == quality).with_for_update())
                if not video or video.active_generation_id != gen or not row:
                    continue
                if not row.is_ready:
                    row.playlist_path, row.size_bytes, row.is_ready = relative, int(data["size"]), True
                    from app.security.auth import record_audit_log
                    await record_audit_log(db, "VIDEO_QUALITY_RESTORED", user_id=uuid.UUID(data["actor"]),
                        target_entity="video", target_id=str(vid),
                        metadata_json={"quality": quality, "size_bytes": int(data["size"]), "result": "recovered",
                                       "generation_id": str(gen), "rendition_id": str(row.id)})
                    await db.commit()
                    try:
                        from app.security.playback_session import invalidate_playback_authz_video
                        from app.core.redis import get_session_client
                        await invalidate_playback_authz_video(get_session_client(), str(vid))
                    except Exception:
                        log.warning("Playback cache invalidation deferred after restore recovery")
                finish(data, target)
        except Exception as exc:
            log.warning("Quality restore recovery deferred: %s", type(exc).__name__)


def clean_restore_sessions():
    from app.api.v1.studio_quality_restore import locked
    root = Path(settings.STORAGE_TEMP_PATH) / "quality-restore-sessions"
    if not root.is_dir() or root.is_symlink():
        return
    cutoff = time.time() - 7 * 86400
    for directory in root.iterdir():
        try:
            uuid.UUID(directory.name)
            if directory.is_symlink() or not directory.is_dir():
                continue
            meta = directory / "session.json"
            archive = directory / "archive.zip"
            if meta.is_symlink() or not meta.is_file() or meta.stat().st_mtime >= cutoff:
                continue
            if archive.exists() and (archive.is_symlink() or archive.stat().st_mtime >= cutoff):
                continue
            with locked(directory):
                # The lock excludes active finalization; abandoned sessions expire after seven days.
                data = json.loads(meta.read_text())
                if data.get("state") not in ("uploading", "finalizing", "complete"):
                    continue
                if any(p.name not in {".lock", "session.json", "session.tmp", "archive.zip"} or p.is_symlink()
                       or not p.is_file() for p in directory.iterdir()):
                    continue
                for name in ("archive.zip", "session.tmp", "session.json"):
                    (directory / name).unlink(missing_ok=True)
            # Leave the lock inode in place so concurrent callers cannot acquire a different lock.
        except Exception as exc:
            log.debug("Restore session cleanup deferred: %s", type(exc).__name__)
