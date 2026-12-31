"""Read-only, ownership-scoped search for the administration console."""
from fastapi import APIRouter, Depends, Query, Response
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.video import Video, TranscodeJob, TranscodeJobStatus
from app.security.auth import require_owner_or_admin
from app.security.ownership import owner_scope

router = APIRouter(tags=["Console search"])


@router.get("/admin/console-search")
async def console_search(response: Response, q: str = Query(min_length=2, max_length=100),
                         db: AsyncSession = Depends(get_db), user=Depends(require_owner_or_admin)):
    response.headers["Cache-Control"] = "private, no-store"
    term = q.strip()
    if len(term) < 2:
        return {"videos": [], "series": []}
    filters = [Video.trashed_at.is_(None), Video.is_test_content.is_(False)]
    scope = owner_scope(user)
    if scope is not None:
        filters.append(Video.user_id == scope)
    videos = (await db.execute(
        select(Video.id, Video.title, Video.series_name, Video.status)
        .where(*filters, Video.title.icontains(term, autoescape=True))
        .order_by(Video.title, Video.id).limit(8)
    )).all()
    series = (await db.execute(
        select(Video.series_name).where(*filters, Video.series_name.isnot(None),
            Video.series_name.icontains(term, autoescape=True))
        .distinct().order_by(Video.series_name).limit(8)
    )).scalars().all()
    return {"videos": [{"id": str(v.id), "title": v.title, "series": v.series_name,
                        "status": v.status.value if hasattr(v.status, "value") else str(v.status)}
                       for v in videos], "series": series}


@router.get("/admin/console-activity")
async def console_activity(response: Response, db: AsyncSession = Depends(get_db),
                           user=Depends(require_owner_or_admin)):
    """Recent failed processing jobs for the console notification menu."""
    response.headers["Cache-Control"] = "private, no-store"
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    filters = [TranscodeJob.status == TranscodeJobStatus.FAILED, Video.trashed_at.is_(None),
               Video.is_test_content.is_(False),
               func.coalesce(TranscodeJob.completed_at, TranscodeJob.created_at) >= cutoff]
    scope = owner_scope(user)
    if scope is not None:
        filters.append(Video.user_id == scope)
    base = select(TranscodeJob).join(Video, TranscodeJob.video_id == Video.id).where(*filters)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await db.execute(select(TranscodeJob.video_id, Video.title)
        .join(Video, TranscodeJob.video_id == Video.id).where(*filters)
        .order_by(func.coalesce(TranscodeJob.completed_at, TranscodeJob.created_at).desc()).limit(5))).all()
    return {"failed_count": total, "items": [{"video_id": str(r.video_id), "title": r.title} for r in rows]}
