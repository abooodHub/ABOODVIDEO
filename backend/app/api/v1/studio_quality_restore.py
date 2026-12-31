"""Resumable, owner-authorized restoration of existing local HLS renditions."""
import asyncio
import hashlib
import json
import os
import shutil
if os.name == "nt":
    import msvcrt
else:
    import fcntl
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid5, NAMESPACE_URL
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.models.user import User, UserRole
from app.models.video import Video, VideoRendition
from app.security.api_key import require_all_api_key_scopes
from app.security.ownership import require_video_owner
from app.api.v1.admin_quality_settings import Quality, restore_candidate, restore_quality
from app.services.quality_restore import MAX_BYTES
from app.services.upload_admission import upload_admission
from app.services.quality_settings import QUALITY_ORDER

router = APIRouter(prefix="/studio/quality-restore", tags=["Studio Quality Restore"])


async def restore_owner(key=Depends(require_all_api_key_scopes("packages:create", "packages:write", "packages:publish")),
                        db: AsyncSession = Depends(get_db)):
    user = await db.get(User, key.user_id)
    if not user or not user.is_active or user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(403, "استعادة الجودة تتطلب حساب إدارة فعالًا")
    return user


class RestoreInit(BaseModel):
    video_id: UUID
    quality: Quality
    size: int = Field(gt=0, le=MAX_BYTES)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    digest_mode: Literal["sha256", "chunk16-v1"] = "sha256"


def session_dir(session_id):
    return Path(settings.STORAGE_TEMP_PATH) / "quality-restore-sessions" / str(session_id)


@contextmanager
def locked(directory):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / ".lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise HTTPException(409, "الاستعادة قيد التنفيذ، أعد المحاولة")
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def read_meta(directory, user):
    try:
        data = json.loads((directory / "session.json").read_text())
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "جلسة الاستعادة غير موجودة")
    if data["owner"] != str(user.id):
        raise HTTPException(404, "جلسة الاستعادة غير موجودة")
    return data


def save_meta(directory, data):
    temporary = directory / "session.tmp"
    temporary.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temporary, directory / "session.json")


def offset(directory):
    path = directory / "archive.zip"
    return path.stat().st_size if path.exists() else 0


def digest(path, mode="sha256"):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        if mode == "chunk16-v1":
            for chunk in iter(lambda: stream.read(16 * 1024 * 1024), b""):
                h.update(hashlib.sha256(chunk).digest())
        else:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
    return h.hexdigest()


async def authorized_video(db, video_id, user):
    return require_video_owner(await db.get(Video, video_id), user)


@router.get("/catalog")
async def catalog(response: Response, name: str | None = Query(None, max_length=150),
                  user=Depends(restore_owner), db: AsyncSession = Depends(get_db)):
    from app.models.video import VideoStatus
    from app.security.ownership import owner_scope
    response.headers["Cache-Control"] = "no-store"
    filters = [Video.trashed_at.is_(None), Video.status == VideoStatus.READY]
    if owner_scope(user) is not None:
        filters.append(Video.user_id == user.id)
    if name is None:
        names = (await db.scalars(select(Video.series_name).where(*filters,
            Video.series_name.is_not(None)).distinct().order_by(Video.series_name))).all()
        return {"series": [n for n in names if n]}
    videos = (await db.scalars(select(Video).where(*filters, Video.series_name == name)
        .order_by(Video.season_number, Video.episode_number, Video.id).limit(5001))).all()
    if len(videos) > 5000:
        raise HTTPException(409, "عدد الحلقات يتجاوز حد المعاينة")
    missing = {}
    if videos:
        rows = (await db.execute(select(VideoRendition.video_id, VideoRendition.quality_label).where(
            VideoRendition.video_id.in_([v.id for v in videos]), VideoRendition.is_ready.is_(False)))).all()
        for vid, quality in rows:
            missing.setdefault(vid, set()).add(quality)
    return {"episodes": [{"id": str(v.id), "title": v.title, "season": v.season_number,
        "episode": v.episode_number, "missing": [q for q in QUALITY_ORDER if q in missing.get(v.id, set())]}
        for v in videos]}


@router.post("/init")
async def init(payload: RestoreInit, user=Depends(restore_owner), db: AsyncSession = Depends(get_db),
               _admission: None = Depends(upload_admission)):
    await authorized_video(db, payload.video_id, user)
    identity = f"abv-restore-v1:{user.id}:{payload.video_id}:{payload.quality}:{payload.sha256}"
    if payload.digest_mode != "sha256":
        identity += ":" + payload.digest_mode
    session_id = uuid5(NAMESPACE_URL, identity)
    directory = session_dir(session_id)
    with locked(directory):
        if (directory / "session.json").exists():
            data = read_meta(directory, user)
            if data["size"] != payload.size:
                raise HTTPException(409, "حجم الأرشيف مختلف")
            if data["state"] == "complete":
                ready = await db.scalar(select(VideoRendition.is_ready).where(
                    VideoRendition.video_id == payload.video_id, VideoRendition.quality_label == payload.quality))
                if not ready:
                    data["state"] = "uploading"
                    save_meta(directory, data)
        else:
            try:
                await restore_candidate(db, payload.video_id, payload.quality)
            except (ValueError, OSError) as exc:
                raise HTTPException(409, str(exc)) from exc
            data = {"owner": str(user.id), "video": str(payload.video_id), "quality": payload.quality,
                    "size": payload.size, "sha256": payload.sha256, "digest_mode": payload.digest_mode, "state": "uploading"}
            save_meta(directory, data)
        return {"session_id": str(session_id), "offset": offset(directory), "state": data["state"]}


@router.get("/{session_id}")
async def status(session_id: UUID, user=Depends(restore_owner), db: AsyncSession = Depends(get_db)):
    directory = session_dir(session_id)
    if not directory.exists():
        raise HTTPException(404, "جلسة الاستعادة غير موجودة")
    with locked(directory):
        data = read_meta(directory, user)
        await authorized_video(db, UUID(data["video"]), user)
        return {"offset": offset(directory), "state": data["state"]}


@router.put("/{session_id}/chunk")
async def chunk(session_id: UUID, request: Request, offset_bytes: int = Query(ge=0),
                user=Depends(restore_owner), db: AsyncSession = Depends(get_db)):
    from app.api.v1.studio_packages import read_archive_chunk
    directory = session_dir(session_id)
    if not directory.exists():
        raise HTTPException(404, "جلسة الاستعادة غير موجودة")
    body = await read_archive_chunk(request)
    with locked(directory):
        data = read_meta(directory, user)
        await authorized_video(db, UUID(data["video"]), user)
        if data["state"] != "uploading":
            raise HTTPException(409, "الجلسة لا تقبل مقاطع جديدة")
        current = offset(directory)
        path = directory / "archive.zip"
        if offset_bytes < current and offset_bytes + len(body) <= current:
            with path.open("rb") as stream:
                stream.seek(offset_bytes)
                if stream.read(len(body)) == body:
                    return {"offset": current}
        if current != offset_bytes or current + len(body) > data["size"]:
            raise HTTPException(409, "موضع الرفع غير مطابق")
        if shutil.disk_usage(directory).free < len(body) + settings.STORAGE_MIN_FREE_BYTES:
            raise HTTPException(507, "المساحة المتاحة غير كافية لاستكمال الرفع")
        with path.open("ab") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        return {"offset": current + len(body)}


@router.post("/{session_id}/finalize")
async def finalize(session_id: UUID, user=Depends(restore_owner), db: AsyncSession = Depends(get_db),
                   redis_conn=Depends(get_redis)):
    directory = session_dir(session_id)
    if not directory.exists():
        raise HTTPException(404, "جلسة الاستعادة غير موجودة")
    with locked(directory):
        data = read_meta(directory, user)
        video_id = UUID(data["video"])
        await authorized_video(db, video_id, user)
        if data["state"] == "complete":
            return {"restored": True}
        if data["state"] == "finalizing":
            ready = await db.scalar(select(VideoRendition.is_ready).where(
                VideoRendition.video_id == video_id, VideoRendition.quality_label == data["quality"]))
            if ready:
                data["state"] = "complete"
                save_meta(directory, data)
                (directory / "archive.zip").unlink(missing_ok=True)
                return {"restored": True}
        path = directory / "archive.zip"
        if offset(directory) != data["size"] or not path.exists():
            raise HTTPException(409, "الأرشيف غير مكتمل")
        if await asyncio.to_thread(digest, path, data.get("digest_mode", "sha256")) != data["sha256"]:
            raise HTTPException(422, "بصمة الأرشيف لا تطابق الملف المحلي")
        data["state"] = "finalizing"
        save_meta(directory, data)
        try:
            with path.open("rb") as stream:
                result = await restore_quality(video_id, data["quality"], Response(), True,
                    UploadFile(file=stream, filename="quality.zip"), db, redis_conn, user)
        except Exception:
            data["state"] = "uploading"
            save_meta(directory, data)
            raise
        data["state"] = "complete"
        save_meta(directory, data)
        path.unlink(missing_ok=True)
        return result
