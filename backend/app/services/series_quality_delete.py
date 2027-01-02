"""Bulk removal of isolated local quality directories."""
import asyncio
import logging
import os
import shutil
import stat
import uuid
from pathlib import Path
from sqlalchemy import select
from app.core.config import settings
from app.models.video import Video, VideoRendition, VideoStatus, TranscodeJob, TranscodeJobStatus
from app.models.storage import StorageReplica, StorageJob
from app.models.setting import SystemSetting
from app.services.quality_settings import QUALITY_ORDER
from app.services.series_quality import series_quality_key, parse_disabled

log = logging.getLogger(__name__)
EXTENSIONS = {".m3u8", ".ts", ".m4s", ".mp4", ".m4a", ".aac", ".vtt"}

def inspect_directory(video_id, generation, quality, playlist, fingerprint):
    if quality not in QUALITY_ORDER or not generation or fingerprint == "hls_bundle_sha256":
        return None
    expected = f"videos/{video_id}/generations/{generation}/{quality}/index.m3u8"
    relative = f"generations/{generation}/{quality}/index.m3u8"
    if (playlist or "").replace("\\", "/").lstrip("/") not in (expected, relative):
        return None
    root = Path(settings.STORAGE_VIDEOS_PATH).resolve()
    directory = root / str(video_id) / "generations" / str(generation) / quality
    if directory.resolve() != directory or not directory.is_dir() or not (directory / "index.m3u8").is_file():
        return None
    size = 0
    # scandir reuses directory metadata and avoids repeated path lookups per segment.
    with os.scandir(directory) as entries:
        for entry in entries:
            if Path(entry.name).suffix.lower() not in EXTENSIONS:
                return None
            info = entry.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                return None
            size += info.st_size
    return directory, size

async def build_plan(db, name, qualities, lock=False, video_id=None, video_ids=None):
    if not name and video_id is None and video_ids is None:
        raise ValueError("A series or video is required")
    scope = Video.id.in_(video_ids) if video_ids is not None else (Video.id == video_id if video_id is not None else Video.series_name == name)
    stmt = select(Video).where(scope, Video.trashed_at.is_(None))
    if lock:
        stmt = stmt.with_for_update()
    videos = (await db.scalars(stmt)).all()
    if not videos:
        return [], 0
    ids = [v.id for v in videos]
    renditions = (await db.scalars(select(VideoRendition).where(VideoRendition.video_id.in_(ids),
        VideoRendition.is_ready.is_(True)))).all()
    replicas = (await db.execute(select(StorageReplica.video_id, StorageReplica.generation_id)
        .where(StorageReplica.video_id.in_(ids)))).all()
    jobs = (await db.execute(select(StorageJob.video_id, StorageJob.generation_id)
        .where(StorageJob.video_id.in_(ids)))).all()
    active = set((await db.scalars(select(TranscodeJob.video_id).where(TranscodeJob.video_id.in_(ids),
        TranscodeJob.status.in_([TranscodeJobStatus.QUEUED, TranscodeJobStatus.PROBING,
            TranscodeJobStatus.PROCESSING, TranscodeJobStatus.VERIFYING])))).all())
    protected = set(replicas) | set(jobs)
    names = {v.series_name for v in videos if v.series_name}
    keys = {series_quality_key(n): n for n in names}
    settings_rows = (await db.scalars(select(SystemSetting).where(SystemSetting.key.in_(keys)))).all() if keys else []
    policies = {keys[r.key]: parse_disabled(r.value) for r in settings_rows}
    from app.api.v1.playback import _viewer_quality_policy
    globally_allowed = await _viewer_quality_policy(db)
    by_video = {}
    for r in renditions:
        by_video.setdefault(r.video_id, []).append(r)
    plan, skipped = [], 0
    for video in videos:
        allowed = globally_allowed - policies.get(video.series_name, set())
        rows = by_video.get(video.id, [])
        selected = [r for r in rows if r.quality_label in qualities]
        if not selected:
            continue
        remaining = {r.quality_label for r in rows} - set(qualities)
        if (video.status != VideoStatus.READY or video.id in active
            or (video.id, video.active_generation_id) in protected or not remaining.intersection(allowed)):
            skipped += len(selected)
            continue
        for r in selected:
            try:
                checked = await asyncio.to_thread(inspect_directory, video.id, video.active_generation_id,
                    r.quality_label, r.playlist_path, video.source_fingerprint_kind)
            except OSError:
                checked = None
            if not checked:
                skipped += 1
                continue
            directory, size = checked
            plan.append((r, directory, size))
    return plan, skipped

async def remove_plan(db, plan, *, actor=None, action="VIDEO_QUALITIES_REMOVED"):
    staged = []
    try:
        for rendition, directory, size in plan:
            target = directory.with_name(".removed-" + str(uuid.uuid4()))
            await asyncio.to_thread(directory.rename, target)
            staged.append((directory, target, size))
            rendition.is_ready = False
            rendition.size_bytes = 0
            rendition.playlist_path = None
        if actor is not None:
            from app.security.auth import record_audit_log
            from app.models.audit import AuditLog
            for rendition, _, size in plan:
                db.add(AuditLog(user_id=actor.id, action=action, target_entity='video', target_id=str(rendition.video_id),
                                metadata_json={'quality': rendition.quality_label, 'size_bytes': size, 'result': 'success'}))
            await record_audit_log(db, action, user_id=actor.id, target_entity="video_quality",
                metadata_json={"result": "success", "count": len(plan),
                               "size_bytes": sum(size for _, _, size in plan)})
        await db.commit()
    except Exception:
        await db.rollback()
        for original, target, _ in reversed(staged):
            try:
                await asyncio.to_thread(target.rename, original)
            except OSError:
                log.exception("Could not restore staged quality directory %s", target)
        raise
    removed_bytes = 0
    pending = 0
    for _, target, size in staged:
        try:
            await asyncio.to_thread(shutil.rmtree, target)
            removed_bytes += size
        except OSError:
            pending += 1
            log.exception("Could not clean staged quality directory %s", target)
    return removed_bytes, pending


async def resolve_selection(db, items):
    from sqlalchemy import or_
    from app.models.folder import Folder
    from app.models.series import Series, Season
    models = {"folder": Folder, "series": Series, "season": Season, "video": Video}
    groups = {key: {item.id for item in items if item.type == key} for key in models}
    for key, ids in groups.items():
        if not ids:
            continue
        model = models[key]
        found = set((await db.scalars(select(model.id).where(model.id.in_(ids), model.trashed_at.is_(None)))).all())
        if found != ids:
            raise ValueError("Selection contains missing or trashed items")
    folders = set(groups["folder"])
    if folders:
        frontier = set(folders)
        while frontier:
            children = set((await db.scalars(select(Folder.id).where(
                Folder.parent_id.in_(frontier), Folder.trashed_at.is_(None)))).all())
            frontier = children - folders
            folders.update(frontier)
    series = set(groups["series"])
    if folders:
        series.update((await db.scalars(select(Series.id).where(
            Series.parent_folder_id.in_(folders), Series.trashed_at.is_(None)))).all())
    seasons = set(groups["season"])
    if series:
        seasons.update((await db.scalars(select(Season.id).where(
            Season.series_id.in_(series), Season.trashed_at.is_(None)))).all())
    conditions = []
    for col, values in [(Video.id, groups["video"]), (Video.folder_id, folders),
                        (Video.series_id, series), (Video.season_id, seasons)]:
        if values:
            conditions.append(col.in_(values))
    if not conditions:
        return set()
    return set((await db.scalars(select(Video.id).where(or_(*conditions),
        Video.trashed_at.is_(None)))).all())

def plan_digest(plan):
    import hashlib
    records = sorted(f"{r.id}:{path}:{size}" for r, path, size in plan)
    return hashlib.sha256("\n".join(records).encode()).hexdigest()
