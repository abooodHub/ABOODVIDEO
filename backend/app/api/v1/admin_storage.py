"""Read-only, permission-protected managed-storage accounting."""

import asyncio
import shutil
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Response, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.package import PackageSessionStatus, PackageUploadSession
from app.models.upload import UploadSession, UploadSessionStatus
from app.models.user import User
from app.models.video import (
    TranscodeJob, TranscodeJobStatus, Video, VideoFontAsset, VideoRendition,
    VideoStatus, VideoSubtitle,
)
from app.security.auth import Permission, require_permission
from app.security.api_key import get_current_api_key
from app.security.csrf import check_csrf_protection
from app.services.storage_accounting import (
    find_missing_managed_objects, find_orphan_temporary_resources, scan_managed_storage,
)


router = APIRouter(prefix="/admin/storage", tags=["Admin Storage"])


@router.get("/review")
async def storage_review(
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    _operator: User = Depends(require_permission(Permission.SYSTEM_READ)),
    db: AsyncSession = Depends(get_db),
):
    """Inspect local orphan candidates on demand and report transfer jobs."""
    from app.models.storage import StorageJob
    from app.services.storage_review import review_orphan_videos

    response.headers["Cache-Control"] = "no-store"
    known = {str(value) for value in (await db.scalars(select(Video.id))).all()}
    review = await asyncio.to_thread(
        review_orphan_videos, Path(settings.STORAGE_VIDEOS_PATH), known,
        offset=offset, limit=limit,
    )
    jobs = (await db.scalars(select(StorageJob).order_by(StorageJob.created_at.desc()).limit(50))).all()
    return {"review": review, "jobs": [
        {"id": str(job.id), "video_id": str(job.video_id), "status": job.status,
         "updated_at": job.updated_at, "error": job.error}
        for job in jobs
    ]}


@router.get("/summary")
async def storage_summary(
    _operator: User = Depends(require_permission(Permission.SYSTEM_READ)),
    db: AsyncSession = Depends(get_db),
):
    video_rows = (await db.execute(select(
        Video.id, Video.trashed_at, Video.status, Video.active_generation_id,
        Video.source_path, Video.master_playlist_path, Video.poster_path,
    ))).all()
    video_states = {}
    video_generations = {}
    managed_references = []

    def add_video_reference(kind, identity, video_id, generation_id, raw_path):
        if not raw_path:
            return
        path = str(raw_path).replace("\\", "/")
        if not Path(path).is_absolute():
            if path.startswith("videos/"):
                pass
            elif path.startswith("generations/"):
                path = f"videos/{video_id}/{path}"
            else:
                suffix = f"generations/{generation_id}/{path}" if generation_id else path
                path = f"videos/{video_id}/{suffix}"
        managed_references.append({"kind": kind, "identity": str(identity), "path": path})

    for video_id, trashed_at, status, generation_id, source_path, master_path, poster_path in video_rows:
        if trashed_at is not None:
            state = "trash"
        elif status == VideoStatus.READY and generation_id is not None:
            state = "published"
        else:
            state = "unpublished"
        video_states[str(video_id)] = state
        video_generations[video_id] = generation_id
        if source_path:
            add_video_reference("video_source", video_id, video_id, generation_id, source_path)
        if status == VideoStatus.READY and generation_id is not None:
            add_video_reference("video_master_playlist", video_id, video_id, generation_id, master_path)
            add_video_reference("video_poster", video_id, video_id, generation_id, poster_path)

    rendition_rows = (await db.execute(select(
        VideoRendition.id, VideoRendition.video_id, VideoRendition.playlist_path,
    ).where(VideoRendition.is_ready.is_(True)))).all()
    for rendition_id, video_id, playlist_path in rendition_rows:
        generation_id = video_generations.get(video_id)
        add_video_reference("video_rendition_playlist", rendition_id, video_id, generation_id, playlist_path)

    subtitle_rows = (await db.execute(select(
        VideoSubtitle.id, VideoSubtitle.video_id, VideoSubtitle.generation_id,
        VideoSubtitle.source_path, VideoSubtitle.webvtt_path,
    ).where(VideoSubtitle.is_playable.is_(True)))).all()
    for subtitle_id, video_id, generation_id, source_path, webvtt_path in subtitle_rows:
        add_video_reference("video_subtitle_source", subtitle_id, video_id, generation_id, source_path)
        add_video_reference("video_subtitle_webvtt", subtitle_id, video_id, generation_id, webvtt_path)

    font_rows = (await db.execute(select(
        VideoFontAsset.id, VideoFontAsset.video_id, VideoFontAsset.generation_id,
        VideoFontAsset.relative_path,
    ))).all()
    for font_id, video_id, generation_id, relative_path in font_rows:
        add_video_reference("video_font_asset", font_id, video_id, generation_id, relative_path)

    active_job_rows = (await db.execute(
        select(TranscodeJob.video_id, TranscodeJob.id).where(TranscodeJob.status.in_(
            [TranscodeJobStatus.QUEUED, TranscodeJobStatus.PROBING,
             TranscodeJobStatus.PROCESSING, TranscodeJobStatus.VERIFYING]
        ))
    )).all()
    active_upload_rows = (await db.execute(
        select(UploadSession.id).where(
            UploadSession.status.in_([UploadSessionStatus.INITIATED, UploadSessionStatus.UPLOADING, UploadSessionStatus.PAUSED]),
            UploadSession.expires_at > datetime.now(timezone.utc),
        )
    )).scalars().all()
    active_package_rows = (await db.execute(
        select(PackageUploadSession.video_id, PackageUploadSession.id).where(
            PackageUploadSession.status.in_([
                PackageSessionStatus.INITIALIZED.value, PackageSessionStatus.UPLOADING.value,
                PackageSessionStatus.UPLOADED.value, PackageSessionStatus.QUEUED_FOR_VERIFICATION.value,
                PackageSessionStatus.VERIFYING.value, PackageSessionStatus.PROMOTING.value,
            ]),
            PackageUploadSession.expires_at > datetime.now(timezone.utc),
        )
    )).all()

    active_transcodes = {(str(video_id), str(job_id)) for video_id, job_id in active_job_rows}
    active_packages = {(str(video_id), str(session_id)) for video_id, session_id in active_package_rows}
    managed, temporary_orphans = await asyncio.gather(
        asyncio.to_thread(scan_managed_storage, video_states),
        asyncio.to_thread(
            find_orphan_temporary_resources,
            active_transcodes=active_transcodes,
            active_upload_ids={str(upload_id) for upload_id in active_upload_rows},
            active_package_sessions=active_packages,
        ),
    )
    missing_managed_objects = await asyncio.to_thread(find_missing_managed_objects, managed_references)
    disk_root = Path(settings.STORAGE_BASE_PATH)
    try:
        total, used, free = shutil.disk_usage(str(disk_root))
        used_percent = round(used * 100 / total, 2) if total else 0.0
        filesystem = {"total_bytes": total, "used_bytes": used, "free_bytes": free, "used_percent": used_percent}
        filesystem_status = "critical" if (
            used_percent >= settings.STORAGE_HARD_THRESHOLD_PERCENT or free < settings.STORAGE_MIN_FREE_BYTES
        ) else "warning" if used_percent >= settings.STORAGE_SOFT_THRESHOLD_PERCENT else "healthy"
    except OSError:
        filesystem = {"total_bytes": None, "used_bytes": None, "free_bytes": None, "used_percent": None}
        filesystem_status = "unknown"
    return {
        **managed,
        "orphan_temporary_resources": temporary_orphans,
        "missing_managed_objects": missing_managed_objects,
        "filesystem": filesystem,
        "filesystem_status": filesystem_status,
        "working_space_safety_margin_bytes": settings.STORAGE_SAFETY_MARGIN_BYTES,
        "storage_cleanup_automatic": False,
    }

@router.get("/local-backups")
async def local_backups(response: Response, _user: User = Depends(require_permission(Permission.SYSTEM_READ))):
    import json
    from app.services.local_backup import PREFIX, snapshots, directory
    from app.core.redis import get_cache_client
    response.headers["Cache-Control"] = "no-store"
    raw = await get_cache_client().get(PREFIX + "status")
    files = await asyncio.to_thread(snapshots)
    verification = directory() / "verification.json"
    try:
        verified = json.loads(verification.read_text()) if verification.is_file() and not verification.is_symlink() else None
    except (OSError, ValueError):
        verified = None
    return {"enabled": settings.LOCAL_BACKUP_ENABLED, "keep_days": settings.LOCAL_BACKUP_KEEP_DAYS,
            "verification": verified, "status": json.loads(raw) if raw else None,
            "files": [{"name": p.name, "bytes": p.stat().st_size} for p in files[:30]]}


@router.post("/local-backups", dependencies=[Depends(check_csrf_protection)])
async def create_local_backup(_user: User = Depends(require_permission(Permission.SETTINGS_WRITE))):
    from app.services.local_backup import start_backup
    # CSRF is enforced by the API dependency below.
    start_backup()
    return {"accepted": True}


@router.get("/local-backups/{name}/download")
async def download_local_backup(name: str, _user: User = Depends(require_permission(Permission.SETTINGS_WRITE))):
    from app.services.local_backup import NAME, directory
    if not NAME.fullmatch(name):
        raise HTTPException(404, "النسخة غير موجودة")
    path = directory() / name
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "النسخة غير موجودة")
    return FileResponse(path, filename=name, media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


async def backup_export_key(key=Depends(get_current_api_key)):
    from app.models.user import UserRole
    if "backups:read" not in key.scopes or key.user.role != UserRole.OWNER or not key.user.is_active:
        raise HTTPException(403, "An active owner backup key is required")
    return key


@router.get("/backup-export/latest")
async def backup_export_latest(response: Response, key=Depends(backup_export_key)):
    import hashlib
    from app.services.local_backup import snapshots
    from app.core.redis import get_cache_client
    from app.security.api_key import check_api_key_rate_limit
    await check_api_key_rate_limit(key.id, "backup-export", 30, 3600, get_cache_client())
    files = await asyncio.to_thread(snapshots)
    if not files:
        raise HTTPException(404, "No backup available")
    path = files[0]
    def checksum():
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    response.headers["Cache-Control"] = "no-store"
    return {"name": path.name, "bytes": path.stat().st_size, "sha256": await asyncio.to_thread(checksum)}


@router.get("/backup-export/{name}")
async def backup_export_file(name: str, key=Depends(backup_export_key)):
    from app.services.local_backup import NAME, directory
    from app.core.redis import get_cache_client
    from app.security.api_key import check_api_key_rate_limit
    if not NAME.fullmatch(name):
        raise HTTPException(404, "Backup not found")
    path = directory() / name
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Backup not found")
    await check_api_key_rate_limit(key.id, "backup-download", 30, 3600, get_cache_client())
    return FileResponse(path, filename=name, media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

@router.get("/operational-alerts")
async def operational_alerts(response: Response, _user: User = Depends(require_permission(Permission.SYSTEM_READ))):
    import json
    from datetime import timedelta
    from app.core.redis import get_cache_client
    from app.services.local_backup import PREFIX as BACKUP, snapshots, NAME
    from app.services.quality_monitor import PREFIX as QUALITY
    response.headers["Cache-Control"] = "no-store"
    cache = get_cache_client()
    alerts = []
    raw = await cache.get("monitor:status")
    if raw:
        alerts.extend(json.loads(raw).get("issues", []))
    raw = await cache.get(BACKUP + "status")
    backup = json.loads(raw) if raw else {}
    if settings.LOCAL_BACKUP_ENABLED:
        files = await asyncio.to_thread(snapshots)
        if backup.get("state") == "failed":
            alerts.append("فشل آخر نسخ احتياطي محلي")
        elif not files:
            alerts.append("لم تُنشأ نسخة محلية لقاعدة البيانات بعد")
        elif datetime.now(timezone.utc).timestamp() - files[0].stat().st_mtime > timedelta(hours=36).total_seconds():
            alerts.append("آخر نسخة محلية أقدم من 36 ساعة")
    from app.services.local_backup import directory
    verification = directory() / "verification.json"
    try:
        if verification.is_file() and not verification.is_symlink():
            result = json.loads(verification.read_text())
            if result.get("state") == "failed":
                alerts.append("فشل اختبار استعادة النسخة المحلية")
            elif result.get("state") == "passed":
                checked = datetime.fromisoformat(result["checked_at"])
                if datetime.now(timezone.utc) - checked > timedelta(days=9):
                    alerts.append("اختبار استعادة النسخة المحلية متأخر")
    except (OSError, ValueError, KeyError, TypeError):
        alerts.append("تعذرت قراءة نتيجة اختبار الاستعادة")
    raw = await cache.get(QUALITY + "last-complete")
    if raw:
        counts = json.loads(raw)["counts"]
        if counts["missing"] or counts["invalid"]:
            alerts.append(f"فحص المكتبة وجد {counts['missing']} مفقود و{counts['invalid']} غير صالح")
    return {"alerts": alerts}
