"""Read-only integrity review and explicitly confirmed restoration rollback."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile, File
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.redis import get_redis
from app.api.v1 import studio_quality_restore as sessions
from app.models.audit import AuditLog
from app.models.video import Video
from app.security.auth import require_owner_or_admin, require_permission, Permission
from app.core.redis import get_cache_client
from app.security.csrf import check_csrf_protection
from app.security.ownership import require_video_owner
from app.services.quality_integrity import scan_page
from app.services.quality_settings import QUALITY_ORDER
from app.services.upload_admission import upload_admission

router = APIRouter(prefix="/admin/quality-review", tags=["Quality Review"],
    dependencies=[Depends(require_owner_or_admin), Depends(check_csrf_protection)])


class CompareRequest(BaseModel):
    left: str
    right: str


@router.get('/video/{video_id}/changes')
async def video_changes(video_id: UUID, response: Response, user=Depends(require_owner_or_admin),
                        db: AsyncSession = Depends(get_db)):
    require_video_owner(await db.get(Video, video_id), user)
    response.headers['Cache-Control'] = 'no-store'
    rows = (await db.scalars(select(AuditLog).where(AuditLog.target_entity == 'video',
        AuditLog.target_id == str(video_id)).order_by(AuditLog.created_at.desc()).limit(100))).all()
    return {'items': [{'id': str(r.id), 'action': r.action, 'at': r.created_at,
            'quality': (r.metadata_json or {}).get('quality')} for r in rows]}


@router.post('/video/{video_id}/compare')
async def compare_video(video_id: UUID, payload: CompareRequest, user=Depends(require_owner_or_admin),
                        db: AsyncSession = Depends(get_db)):
    import asyncio
    import subprocess
    import uuid
    from app.services.quality_comparison import compare
    video = require_video_owner(await db.get(Video, video_id), user)
    cache = get_cache_client(); token = str(uuid.uuid4()); lock = 'quality-comparison:lock'
    if not await cache.set(lock, token, nx=True, ex=240):
        raise HTTPException(409, 'هناك مقارنة أخرى قيد العمل')
    try:
        return await asyncio.to_thread(compare, video, payload.left, payload.right)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(422, 'تعذر مقارنة ملفات الجودة المحلية غير المشفرة') from exc
    finally:
        await cache.eval("if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end", 1, lock, token)


@router.post('/subtitles/{subtitle_id}/restore')
async def restore_subtitle(subtitle_id: UUID, file: UploadFile = File(...), user=Depends(require_owner_or_admin),
                           db: AsyncSession = Depends(get_db)):
    import asyncio
    from app.models.video import VideoSubtitle
    from app.services.subtitle_repair import MAX_SIZE, restore_source
    sub = await db.scalar(select(VideoSubtitle).where(VideoSubtitle.id == subtitle_id).with_for_update())
    if not sub:
        raise HTTPException(404, 'الترجمة غير موجودة')
    video = require_video_owner(await db.get(Video, sub.video_id), user)
    data = await file.read(MAX_SIZE + 1)
    try:
        target, relative = await asyncio.to_thread(restore_source, video, sub, data)
    except (ValueError, FileExistsError) as exc:
        raise HTTPException(409, str(exc)) from exc
    try:
        sub.source_path = relative
        db.add(AuditLog(user_id=user.id, action='SUBTITLE_SOURCE_RESTORED', target_entity='video',
                        target_id=str(video.id), metadata_json={'subtitle_id': str(sub.id), 'result': 'success'}))
        await db.commit()
    except Exception:
        await db.rollback()
        target.unlink(missing_ok=True)
        raise
    return {'restored': True, 'subtitle_id': str(sub.id)}


@router.post("/restore-sessions")
async def start_session(payload: sessions.RestoreInit, user=Depends(require_owner_or_admin),
                        db: AsyncSession = Depends(get_db), _admission: None = Depends(upload_admission)):
    return await sessions.init(payload, user, db)


@router.get("/restore-sessions/{session_id}")
async def session_status(session_id: UUID, user=Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db)):
    return await sessions.status(session_id, user, db)


@router.put("/restore-sessions/{session_id}/chunk")
async def session_chunk(session_id: UUID, request: Request, offset_bytes: int = Query(ge=0),
                        user=Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db)):
    return await sessions.chunk(session_id, request, offset_bytes, user, db)


@router.post("/restore-sessions/{session_id}/finalize")
async def session_finalize(session_id: UUID, user=Depends(require_owner_or_admin),
                           db: AsyncSession = Depends(get_db), redis_conn=Depends(get_redis)):
    return await sessions.finalize(session_id, user, db, redis_conn)


@router.get("/integrity")
async def integrity(response: Response, after: UUID | None = None, limit: int = Query(10, ge=1, le=20), deep: bool = False,
                    user=Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    result = await scan_page(db, after, limit, user, deep=deep)
    result.pop("video_ids")
    return result


@router.get("/monitor")
async def monitor_status(response: Response, _user=Depends(require_permission(Permission.SYSTEM_READ)),
                         db: AsyncSession = Depends(get_db)):
    import json
    from app.services.monitoring import policy
    from app.services.quality_monitor import PREFIX
    response.headers["Cache-Control"] = "no-store"
    cache = get_cache_client()
    state = await cache.get(PREFIX + "status")
    enabled = (await policy(db))["enabled"]
    current = await cache.get(PREFIX + "sweep")
    complete = await cache.get(PREFIX + "last-complete")
    return {"last_page": json.loads(state) if state else None, "notifications_enabled": enabled,
            "sweep": json.loads(current) if current else None,
            "last_complete": json.loads(complete) if complete else None}


@router.get("/video/{video_id}/history")
async def history(video_id: UUID, response: Response, user=Depends(require_owner_or_admin),
                  db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    require_video_owner(await db.get(Video, video_id), user)
    events = (await db.scalars(select(AuditLog).where(AuditLog.action == "VIDEO_QUALITY_RESTORED",
        AuditLog.target_entity == "video", AuditLog.target_id == str(video_id))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(50))).all()
    return {"items": [{"id": str(e.id), "quality": (e.metadata_json or {}).get("quality"),
        "size_bytes": (e.metadata_json or {}).get("size_bytes"), "created_at": e.created_at,
        "can_preview_undo": bool((e.metadata_json or {}).get("generation_id"))} for e in events]}


class Undo(BaseModel):
    confirm: str | None = Field(None, pattern="^DELETE$")
    preview_digest: str | None = Field(None, min_length=64, max_length=64)


@router.post("/video/{video_id}/history/{event_id}/undo")
async def undo(video_id: UUID, event_id: UUID, payload: Undo, user=Depends(require_owner_or_admin),
               db: AsyncSession = Depends(get_db)):
    from app.services.series_quality_delete import build_plan, remove_plan, plan_digest
    video = require_video_owner(await db.scalar(select(Video).where(Video.id == video_id).with_for_update()), user)
    event = await db.get(AuditLog, event_id)
    if not event or event.action != "VIDEO_QUALITY_RESTORED" or event.target_entity != "video" or event.target_id != str(video_id):
        raise HTTPException(404, "عملية الاستعادة غير موجودة")
    data = event.metadata_json or {}
    quality = data.get("quality")
    if quality not in QUALITY_ORDER or data.get("generation_id") != str(video.active_generation_id):
        raise HTTPException(409, "تغير جيل الفيديو أو لا تتوفر بيانات التراجع")
    latest = await db.scalar(select(AuditLog.id).where(AuditLog.action == "VIDEO_QUALITY_RESTORED",
        AuditLog.target_id == str(video_id), AuditLog.metadata_json["quality"].astext == quality)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(1))
    if latest != event_id:
        raise HTTPException(409, "توجد عملية استعادة أحدث لهذه الجودة")
    plan, _ = await build_plan(db, None, {quality}, lock=True, video_id=video_id)
    if len(plan) != 1 or str(plan[0][0].id) != data.get("rendition_id"):
        raise HTTPException(409, "الجودة غير متاحة للتراجع الآمن")
    digest = plan_digest(plan)
    if payload.confirm is None:
        return {"quality": quality, "size_bytes": plan[0][2], "preview_digest": digest}
    if payload.preview_digest != digest:
        raise HTTPException(409, "تغيرت الملفات. أعد المعاينة")
    removed, pending = await remove_plan(db, plan, actor=user, action="VIDEO_QUALITY_RESTORE_UNDONE")
    return {"removed_bytes": removed, "pending_cleanup_count": pending}
