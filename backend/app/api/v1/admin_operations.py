"""Operational reports, recovery inventory and reversible episode numbering."""
import asyncio
import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_cache_client
from app.models.audit import AuditLog
from app.models.package import PackageSessionStatus, PackageUploadSession
from app.models.series import Season, Series
from app.models.upload import UploadSession, UploadSessionStatus
from app.models.video import TranscodeJob, TranscodeJobStatus, Video, VideoRendition
from app.security.auth import Permission, require_owner_or_admin, require_permission
from app.security.csrf import check_csrf_protection
from app.security.ownership import owner_scope, require_video_owner
from app.services import daily_report, disk_forecast, monitoring

router = APIRouter(prefix="/admin/operations", tags=["Operations"])


@router.get("/workers")
async def workers(response: Response, _user=Depends(require_permission(Permission.SYSTEM_READ))):
    import time
    from app.core.redis import get_queue_client
    queue = get_queue_client()
    response.headers["Cache-Control"] = "no-store"
    names = sorted(await queue.smembers("worker:registered_workers"))
    rows = []
    names_page = names[:100]
    values = await queue.mget([key for name in names_page for key in
        (f"worker:heartbeat:{name}", f"worker:last_seen:{name}", f"worker:io:{name}")]) if names_page else []
    for index, name in enumerate(names_page):
        alive, seen, io = values[index * 3:index * 3 + 3]
        try:
            age = max(0, round(time.time() - float(seen))) if seen else None
        except (ValueError, TypeError):
            age = None
        try:
            counters = json.loads(io) if alive and io else None
        except (ValueError, TypeError):
            counters = None
        rows.append({"id": name, "online": bool(alive), "last_seen_seconds": age, "io": counters})
    return {"workers": rows, "registered": len(names), "queued": await queue.llen("rq:queue:transcode")}


@router.get("/storage-suggestions")
async def storage_suggestions(response: Response, _user=Depends(require_permission(Permission.SYSTEM_READ)),
                              db: AsyncSession = Depends(get_db)):
    from app.models.storage import StorageReplica
    from app.models.video import VideoStatus
    response.headers["Cache-Control"] = "no-store"
    counts = (select(VideoRendition.video_id, func.count().label("n"))
        .where(VideoRendition.is_ready.is_(True)).group_by(VideoRendition.video_id).subquery())
    busy = select(TranscodeJob.video_id).where(TranscodeJob.status.in_([
        TranscodeJobStatus.QUEUED, TranscodeJobStatus.PROBING, TranscodeJobStatus.PROCESSING,
        TranscodeJobStatus.VERIFYING]))
    replicas = select(StorageReplica.video_id)
    rows = (await db.execute(select(VideoRendition.quality_label, func.count(),
        func.sum(VideoRendition.size_bytes)).join(Video, Video.id == VideoRendition.video_id)
        .join(counts, counts.c.video_id == Video.id).where(Video.trashed_at.is_(None),
        Video.status == VideoStatus.READY, Video.active_generation_id.isnot(None),
        VideoRendition.is_ready.is_(True), VideoRendition.size_bytes > 0, counts.c.n > 1,
        Video.source_fingerprint_kind.is_distinct_from("hls_bundle_sha256"),
        Video.id.not_in(busy), Video.id.not_in(replicas))
        .group_by(VideoRendition.quality_label).order_by(func.sum(VideoRendition.size_bytes).desc()).limit(6))).all()
    return {"items": [{"quality": q, "videos": n, "estimated_bytes": int(size)} for q, n, size in rows]}


@router.get("/report")
async def report(response: Response, _user=Depends(require_permission(Permission.SYSTEM_READ)),
                 db: AsyncSession = Depends(get_db)):
    from app.services.local_backup import PREFIX as BACKUP
    from app.services.quality_monitor import PREFIX as QUALITY
    from app.services.operations_monitor import STATUS as OPERATIONS
    response.headers["Cache-Control"] = "no-store"
    cache = get_cache_client()
    now = datetime.now(timezone.utc)
    from app.services.system_telemetry import read_system_telemetry
    disk, resources = await asyncio.gather(
        asyncio.to_thread(shutil.disk_usage, settings.STORAGE_BASE_PATH),
        asyncio.to_thread(read_system_telemetry))
    history = await cache.hgetall(disk_forecast.KEY)
    raw = await cache.mget([BACKUP + "status", QUALITY + "last-complete", "monitor:status", OPERATIONS,
                            daily_report.PREFIX + "latest"])
    backup, integrity, health, operations, daily = [json.loads(x) if x else None for x in raw]
    recent = await daily_report.collect(db, now - timedelta(hours=24), now)
    stats = await monitoring.totals(cache, 24)
    rankings = await monitoring.rankings(cache, 24)
    ids = []
    for key, _ in rankings["video_errors"]:
        try:
            ids.append(UUID(key))
        except ValueError:
            pass
    titles = dict((str(k), v) for k, v in (await db.execute(
        select(Video.id, Video.title).where(Video.id.in_(ids)))).all()) if ids else {}
    return {"generated_at": now, "period_hours": 24, "playback": stats,
        "video_errors": [{"id": k, "title": titles.get(k), "count": int(n)} for k, n in rankings["video_errors"]],
        "failed_transcodes": recent["failed_transcodes"], "backup": backup, "integrity": integrity, "health": health,
        "resources": resources, "operations": operations, "daily": daily, "recent": recent,
        "disk": {"total": disk.total, "used": disk.used, "free": disk.free},
        "forecast": disk_forecast.forecast(history, disk.free, disk.total, now)}


@router.get("/recovery")
async def recovery(response: Response, limit: int = Query(50, ge=1, le=100),
                   user=Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    scope = owner_scope(user)
    jobs = select(TranscodeJob, Video.title).join(Video, Video.id == TranscodeJob.video_id).where(
        TranscodeJob.status.in_([TranscodeJobStatus.FAILED, TranscodeJobStatus.CANCELLED]),
        Video.trashed_at.is_(None))
    uploads = select(UploadSession, Video.title).join(Video, Video.id == UploadSession.video_id).where(
        UploadSession.status.in_([UploadSessionStatus.PAUSED, UploadSessionStatus.EXPIRED]),
        Video.trashed_at.is_(None))
    packages = select(PackageUploadSession, Video.title).join(Video, Video.id == PackageUploadSession.video_id).where(
        PackageUploadSession.status.in_([PackageSessionStatus.FAILED.value, PackageSessionStatus.EXPIRED.value]),
        Video.trashed_at.is_(None))
    if scope is not None:
        jobs = jobs.where(Video.user_id == scope)
        uploads = uploads.where(UploadSession.user_id == scope)
        packages = packages.where(Video.user_id == scope)
    j = (await db.execute(jobs.order_by(TranscodeJob.updated_at.desc()).limit(limit))).all()
    u = (await db.execute(uploads.order_by(UploadSession.updated_at.desc()).limit(limit))).all()
    p = (await db.execute(packages.order_by(PackageUploadSession.created_at.desc()).limit(limit))).all()
    return {"transcodes": [{"id": str(x.id), "video_id": str(x.video_id), "title": title,
        "status": x.status.value, "attempt": x.attempt, "can_retry": x.attempt < x.max_attempts
        and x.status == TranscodeJobStatus.FAILED, "updated_at": x.updated_at} for x, title in j],
        "uploads": [{"id": str(x.id), "video_id": str(x.video_id), "title": title,
        "status": x.status.value, "bytes_received": x.bytes_received, "total_bytes": x.file_size_bytes,
        "expires_at": x.expires_at} for x, title in u],
        "packages": [{"id": str(x.id), "video_id": str(x.video_id), "title": title,
        "status": x.status, "bytes_received": x.completed_bytes, "total_bytes": x.total_bytes} for x, title in p]}


class Numbering(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=500)
    season: int = Field(ge=1, le=9999)
    start: int = Field(ge=1, le=99999)
    digest: str | None = Field(None, min_length=64, max_length=64)


def values(video):
    return {"season_number": video.season_number, "episode_number": video.episode_number,
            "season_id": str(video.season_id) if video.season_id else None,
            "series_id": str(video.series_id) if video.series_id else None, "series_name": video.series_name}


def assign(video, fields):
    video.season_number = fields["season_number"]
    video.episode_number = fields["episode_number"]
    video.season_id = UUID(fields["season_id"]) if fields["season_id"] else None


def digest_changes(changes):
    return hashlib.sha256(json.dumps(changes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@router.post("/episode-numbering", dependencies=[Depends(check_csrf_protection)])
async def number_episodes(payload: Numbering, user=Depends(require_owner_or_admin),
                          db: AsyncSession = Depends(get_db)):
    if len(set(payload.ids)) != len(payload.ids) or payload.start + len(payload.ids) - 1 > 99999:
        raise HTTPException(422, "تحديد أو ترقيم غير صالح")
    rows = (await db.scalars(select(Video).where(Video.id.in_(payload.ids)).order_by(Video.id).with_for_update())).all()
    if len(rows) != len(payload.ids):
        raise HTTPException(404, "لم يتم العثور على جميع الحلقات")
    by_id = {v.id: require_video_owner(v, user) for v in rows}
    if any(v.trashed_at for v in rows) or len({(v.user_id, v.series_id, v.series_name) for v in rows}) != 1:
        raise HTTPException(409, "اختر حلقات من المسلسل نفسه")
    first = rows[0]
    season_id = None
    if first.series_id:
        series = await db.get(Series, first.series_id)
        if not series or series.trashed_at or series.owner_id != first.user_id:
            raise HTTPException(409, "راجع ارتباط المسلسل أولًا")
        seasons = (await db.scalars(select(Season).where(Season.series_id == first.series_id,
            Season.season_number == payload.season, Season.trashed_at.is_(None)))).all()
        if len(seasons) != 1:
            raise HTTPException(409, "أنشئ الموسم المطلوب أو صحح تكراره أولًا")
        season_id = str(seasons[0].id)
    if not first.series_name and not first.series_id:
        raise HTTPException(409, "الحلقات غير مرتبطة بمسلسل")
    changes = [{"id": str(vid), "before": values(by_id[vid]), "after": {
        **values(by_id[vid]), "season_number": payload.season, "episode_number": payload.start + i, "season_id": season_id}}
        for i, vid in enumerate(payload.ids)]
    digest = digest_changes(changes)
    if not payload.digest:
        return {"digest": digest, "changes": [{**c, "title": by_id[UUID(c["id"])].title} for c in changes]}
    if payload.digest != digest:
        raise HTTPException(409, "تغيرت الحلقات. أعد المعاينة")
    group = Video.series_id == first.series_id if first.series_id else (
        (Video.series_id.is_(None)) & (Video.series_name == first.series_name) & (Video.user_id == first.user_id))
    conflict = await db.scalar(select(Video.id).where(group, Video.trashed_at.is_(None),
        Video.id.not_in(payload.ids), Video.season_number == payload.season,
        Video.episode_number >= payload.start, Video.episode_number < payload.start + len(payload.ids)).limit(1))
    if conflict:
        raise HTTPException(409, "توجد حلقات أخرى تستخدم الأرقام المطلوبة")
    for c in changes:
        assign(by_id[UUID(c["id"])], c["after"])
    event = AuditLog(user_id=user.id, action="EPISODES_NUMBERED", target_entity="series_batch",
                     target_id=str(first.series_id) if first.series_id else None, metadata_json={"changes": changes})
    db.add(event)
    await db.commit()
    return {"updated": len(changes), "event_id": str(event.id)}


@router.get("/changes")
async def changes(response: Response, user=Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    query = select(AuditLog).where(AuditLog.action.in_(["EPISODES_NUMBERED", "EPISODES_NUMBERING_UNDONE"]))
    if owner_scope(user) is not None:
        query = query.where(AuditLog.user_id == user.id)
    rows = (await db.scalars(query.order_by(AuditLog.created_at.desc()).limit(50))).all()
    undone = {str((r.metadata_json or {}).get("event_id")) for r in rows if r.action == "EPISODES_NUMBERING_UNDONE"}
    return {"items": [{"id": str(r.id), "action": r.action, "created_at": r.created_at,
        "count": len((r.metadata_json or {}).get("changes", [])), "undone": str(r.id) in undone}
        for r in rows if r.action == "EPISODES_NUMBERED"]}


class UndoNumbering(BaseModel):
    confirm: bool = False


@router.post("/changes/{event_id}/undo", dependencies=[Depends(check_csrf_protection)])
async def undo_numbering(event_id: UUID, payload: UndoNumbering, user=Depends(require_owner_or_admin),
                         db: AsyncSession = Depends(get_db)):
    if not payload.confirm:
        raise HTTPException(422, "التأكيد مطلوب")
    event = await db.scalar(select(AuditLog).where(AuditLog.id == event_id).with_for_update())
    if not event or event.action != "EPISODES_NUMBERED" or (owner_scope(user) is not None and event.user_id != user.id):
        raise HTTPException(404, "العملية غير موجودة")
    previous = await db.scalar(select(AuditLog.id).where(AuditLog.action == "EPISODES_NUMBERING_UNDONE",
        AuditLog.metadata_json["event_id"].astext == str(event_id)).limit(1))
    if previous:
        raise HTTPException(409, "تم التراجع عن العملية مسبقًا")
    changes = (event.metadata_json or {}).get("changes", [])
    ids = [UUID(c["id"]) for c in changes]
    rows = (await db.scalars(select(Video).where(Video.id.in_(ids)).order_by(Video.id).with_for_update())).all()
    by_id = {v.id: require_video_owner(v, user) for v in rows}
    if len(rows) != len(ids) or any(values(by_id[UUID(c["id"])]) != c["after"] for c in changes):
        raise HTTPException(409, "تغيرت الحلقات بعد العملية، تعذر التراجع الآمن")
    first = rows[0]
    group = Video.series_id == first.series_id if first.series_id else (
        Video.series_id.is_(None) & (Video.series_name == first.series_name) & (Video.user_id == first.user_id))
    positions = [and_(Video.season_number == c["before"]["season_number"],
                     Video.episode_number == c["before"]["episode_number"])
                 for c in changes if c["before"]["episode_number"] is not None]
    if positions and await db.scalar(select(Video.id).where(group, Video.trashed_at.is_(None),
            Video.id.not_in(ids), or_(*positions)).limit(1)):
        raise HTTPException(409, "تستخدم حلقات أخرى الأرقام السابقة، تعذر التراجع الآمن")
    for c in changes:
        assign(by_id[UUID(c["id"])], c["before"])
    db.add(AuditLog(user_id=user.id, action="EPISODES_NUMBERING_UNDONE", target_entity="series_batch",
                    metadata_json={"event_id": str(event_id)}))
    await db.commit()
    return {"restored": len(changes)}
