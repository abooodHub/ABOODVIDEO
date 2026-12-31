"""Period reports grouped by the recorded country, device and last quality."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.video import PlaybackSession as Session, Video
from app.security.auth import require_owner_or_admin
from app.security.ownership import owner_scope

router = APIRouter(prefix='/admin/analytics', tags=['Playback dimensions'])


@router.get('/dimensions')
async def dimensions(response: Response, days: int = Query(30, ge=1, le=365),
                     country: str | None = Query(None, pattern=r'^[A-Z]{2}$'),
                     device: str | None = Query(None, pattern=r'^[a-zA-Z0-9_-]{1,32}$'),
                     quality: str | None = Query(None, pattern=r'^(360p|480p|720p|1080p|1440p|2160p)$'),
                     page: int = Query(1, ge=1, le=100000),
                     user=Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db)):
    response.headers['Cache-Control'] = 'private, no-store'
    now = datetime.now(timezone.utc)
    q = case((Session.quality == '4K', '2160p'), else_=func.coalesce(func.nullif(Session.quality, ''), 'unknown'))
    c = func.coalesce(func.nullif(Session.country_code, ''), 'unknown')
    d = func.coalesce(func.nullif(Session.device_type, ''), 'unknown')
    base = (select(c.label('country'), d.label('device'), q.label('quality'),
                   func.count(Session.id).label('sessions'),
                   func.sum(case((Session.is_completed.is_(True), 1), else_=0)).label('views'),
                   func.count(func.distinct(Session.ip_hash)).label('visitors'),
                   func.coalesce(func.sum(Session.bytes_served), 0).label('traffic'))
            .select_from(Session).join(Video, Video.id == Session.video_id)
            .where(Video.trashed_at.is_(None), Session.started_at >= now - timedelta(days=days),
                   Session.started_at <= now))
    if owner_scope(user) is not None:
        base = base.where(Video.user_id == user.id)
    if country: base = base.where(Session.country_code == country)
    if device: base = base.where(Session.device_type == device)
    if quality: base = base.where(q == quality)
    grouped = base.group_by(c, d, q).subquery()
    rows = (await db.execute(select(grouped, func.count().over().label('total'))
        .order_by(grouped.c.traffic.desc(), grouped.c.country, grouped.c.device, grouped.c.quality)
        .offset((page - 1) * 50).limit(50))).all()
    return {'page': page, 'total': int(rows[0].total) if rows else 0,
            'items': [{k: getattr(r, k) for k in ('country', 'device', 'quality', 'sessions', 'views', 'visitors', 'traffic')}
                      for r in rows]}
