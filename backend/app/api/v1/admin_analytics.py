"""Admin Analytics & Telemetry API — Visitors, Views, Top Qualities & Bandwidth Metering."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Dict, Any, List, Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select, func, distinct, desc, case, cast, String
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import settings
from app.security.auth import require_owner_or_admin
from app.models.video import Video, PlaybackSession, VideoStatus, VideoRendition
from app.models.series import Series
from app.security.ownership import owner_scope, require_video_owner
from app.models.setting import SystemSetting
from app.core.redis import get_redis, get_cache_client
from app.security.csrf import check_csrf_protection
from app.services.geo_access import GEO_POLICY_CACHE_KEY, GEO_POLICY_KEY, get_geo_policy, trusted_country_code
import redis.asyncio as aioredis
from redis.exceptions import RedisError
import json
import re

router = APIRouter(prefix="/admin/analytics", tags=["Admin Analytics"])

_COUNTRY_CODE = re.compile(r"^[A-Z]{2}$")


class GeoPolicyPayload(BaseModel):
    enabled: bool
    blocked_countries: list[str] = Field(default_factory=list, max_length=250)


def _format_bytes(num_bytes: Any) -> str:
    """Format bytes into readable human format (KB, MB, GB, TB)."""
    if not num_bytes:
        return "0 B"
    try:
        val = float(num_bytes)
    except (TypeError, ValueError):
        return "0 B"
    if val <= 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if abs(val) < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} EB"


def _format_duration(seconds: Any) -> str:
    """Format duration in seconds into readable MM:SS or HH:MM:SS."""
    if not seconds:
        return "00:00"
    try:
        sec_float = float(seconds)
    except (TypeError, ValueError):
        return "00:00"
    if sec_float <= 0:
        return "00:00"
    m, s = divmod(int(sec_float), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


@router.get("/live")
async def live_metrics(response: Response, db: AsyncSession = Depends(get_db),
                       current_user=Depends(require_owner_or_admin), cache=Depends(get_redis)):
    response.headers["Cache-Control"] = "private, no-store"
    now = datetime.now(timezone.utc)
    scope = owner_scope(current_user)
    filters = [PlaybackSession.last_heartbeat_at.between(now - timedelta(seconds=45), now),
               Video.trashed_at.is_(None)]
    if scope is not None:
        filters.append(Video.user_id == scope)
    sessions, visitors = (await db.execute(
        select(func.count(PlaybackSession.id), func.count(distinct(PlaybackSession.ip_hash)))
        .join(Video).where(*filters)
    )).one()
    rows = (await db.execute(
        select(Video.id, Video.title, func.count(PlaybackSession.id).label("n"))
        .join(PlaybackSession, PlaybackSession.video_id == Video.id).where(*filters)
        .group_by(Video.id, Video.title).order_by(desc("n"), Video.id).limit(5)
    )).all()
    # Use six closed 5-second buckets to smooth uneven player reporting.
    bucket = int(now.timestamp()) // 5
    try:
        samples = await cache.mget([f"analytics:traffic:{scope or 'all'}:{bucket - n}" for n in range(1, 7)])
        mbps = round(sum(int(value or 0) for value in samples) * 8 / 30_000_000, 3)
    except (RedisError, ValueError):
        mbps = None
    return {"sessions": sessions, "visitors": visitors, "mbps": mbps,
            "videos": [{"id": str(vid), "title": title, "sessions": count} for vid, title, count in rows],
            "updated_at": now.isoformat()}


@router.get("/playback-insights")
async def playback_insights(response: Response, days: int = Query(default=30, ge=1, le=30),
                            current_user=Depends(require_owner_or_admin), cache=Depends(get_cache_client)):
    from app.services.playback_insights import insight_totals
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await insight_totals(cache, owner_scope(current_user), days)
    except RedisError as exc:
        raise HTTPException(503, "Playback insights unavailable") from exc


@router.get("/videos/{video_id}/playback-insights")
async def video_playback_insights(video_id: uuid.UUID, response: Response,
                                  days: int = Query(default=7, ge=1, le=30),
                                  current_user=Depends(require_owner_or_admin),
                                  db: AsyncSession = Depends(get_db), cache=Depends(get_cache_client)):
    from app.services.playback_insights import insight_totals
    require_video_owner(await db.get(Video, video_id), current_user)
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await insight_totals(cache, "video:" + str(video_id), days)
    except RedisError as exc:
        raise HTTPException(503, "Playback insights unavailable") from exc


@router.get("/series")
async def series_analytics(
    response: Response,
    days: int = Query(default=30, ge=1, le=365),
    page: int = Query(default=1, ge=1, le=100000),
    limit: int = Query(default=15, ge=1, le=50),
    ranking: Literal["views", "traffic", "visitors"] = "views",
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_owner_or_admin),
    q: Annotated[str | None, Query(max_length=100)] = None,
    quality: Annotated[str | None, Query(pattern=r"^(360p|480p|720p|1080p|1440p|2160p)$")] = None,
):
    """Period totals by series, including legacy names without a series ID."""
    response.headers["Cache-Control"] = "private, no-store"
    now = datetime.now(timezone.utc)
    key = case(
        (Video.series_id.is_not(None), func.concat("id:", cast(Video.series_id, String))),
        else_=func.concat("name:", func.coalesce(Video.series_name, "")),
    )
    name = case(
        (Video.series_id.is_not(None), func.coalesce(Series.title, Video.series_name, "مسلسل")),
        else_=func.coalesce(func.nullif(Video.series_name, ""), "بدون مسلسل"),
    )
    base = (select(key.label("series_key"), name.label("series_name"),
                   PlaybackSession.id.label("session_id"), PlaybackSession.is_completed,
                   PlaybackSession.ip_hash, PlaybackSession.bytes_served, PlaybackSession.quality)
            .select_from(PlaybackSession).join(Video, PlaybackSession.video_id == Video.id)
            .outerjoin(Series, Video.series_id == Series.id)
            .where(Video.trashed_at.is_(None),
                   PlaybackSession.started_at >= now - timedelta(days=days),
                   PlaybackSession.started_at <= now))
    scope = owner_scope(current_user)
    if scope is not None:
        base = base.where(Video.user_id == scope)
    if q and q.strip():
        base = base.where(name.icontains(q.strip(), autoescape=True))
    if quality:
        base = base.where(PlaybackSession.quality.in_(["2160p", "4K"]) if quality == "2160p"
                          else PlaybackSession.quality == quality)
    b = base.subquery()
    totals = (select(b.c.series_key, b.c.series_name,
                     func.sum(case((b.c.is_completed.is_(True), 1), else_=0)).label("views"),
                     func.count(distinct(b.c.ip_hash)).label("visitors"),
                     func.coalesce(func.sum(b.c.bytes_served), 0).label("traffic"))
              .group_by(b.c.series_key, b.c.series_name).subquery())
    order = {"views": totals.c.views, "traffic": totals.c.traffic, "visitors": totals.c.visitors}[ranking]
    rows = (await db.execute(select(totals, func.count().over().label("series_count")).order_by(order.desc(), totals.c.series_key)
                             .offset((page - 1) * limit).limit(limit))).all()
    total = rows[0].series_count if rows else 0
    if not rows and page > 1:
        total = await db.scalar(select(func.count()).select_from(totals)) or 0
    keys = [r.series_key for r in rows]
    qualities = {}
    storage = {}
    if keys:
        qrows = (await db.execute(
            select(b.c.series_key, b.c.quality, func.count(b.c.session_id).label("n"),
                   func.coalesce(func.sum(b.c.bytes_served), 0).label("traffic"))
            .where(b.c.series_key.in_(keys), b.c.quality.is_not(None), b.c.quality != "")
            .group_by(b.c.series_key, b.c.quality)
            .order_by(func.count(b.c.session_id).desc(), b.c.quality)
        )).all()
        for key_value, quality, count, traffic in qrows:
            qualities.setdefault(key_value, []).append({"quality": quality, "count": count,
                "traffic_bytes": int(traffic), "traffic_formatted": _format_bytes(traffic)})
        # Storage is current ready-rendition metadata for the whole series, independent of the period.
        stored = (select(key.label("series_key"), func.coalesce(func.sum(VideoRendition.size_bytes), 0).label("bytes"))
                  .select_from(Video).join(VideoRendition, VideoRendition.video_id == Video.id)
                  .where(Video.trashed_at.is_(None), VideoRendition.is_ready.is_(True), key.in_(keys))
                  .group_by(key))
        if scope is not None:
            stored = stored.where(Video.user_id == scope)
        storage = {r.series_key: int(r.bytes) for r in (await db.execute(stored)).all()}
    return {"page": page, "limit": limit, "total": total, "items": [
        {"key": r.series_key, "name": r.series_name, "views": int(r.views or 0),
         "visitors": int(r.visitors or 0), "traffic_bytes": int(r.traffic or 0),
         "traffic_formatted": _format_bytes(r.traffic),
         "stored_rendition_bytes": storage.get(r.series_key, 0),
         "stored_rendition_formatted": _format_bytes(storage.get(r.series_key, 0)),
         "qualities": qualities.get(r.series_key, [])} for r in rows
    ]}


@router.get("/series/episodes")
async def series_episodes(response: Response, key: str = Query(min_length=5, max_length=160),
                          days: int = Query(30, ge=1, le=365), page: int = Query(1, ge=1, le=100000),
                          db: AsyncSession = Depends(get_db), current_user=Depends(require_owner_or_admin),
                          quality: Annotated[str | None, Query(pattern=r"^(360p|480p|720p|1080p|1440p|2160p)$")] = None):
    """Episode totals with traffic attributed to each session's last recorded quality."""
    response.headers["Cache-Control"] = "private, no-store"
    if key.startswith("id:"):
        try:
            series_filter = Video.series_id == uuid.UUID(key[3:])
        except ValueError:
            raise HTTPException(422, "Invalid series key")
    elif key.startswith("name:"):
        name = key[5:]
        series_filter = (Video.series_id.is_(None)) & (
            (Video.series_name == name) if name else (Video.series_name.is_(None) | (Video.series_name == "")))
    else:
        raise HTTPException(422, "Invalid series key")
    now = datetime.now(timezone.utc)
    filters = [series_filter, Video.trashed_at.is_(None), PlaybackSession.started_at >= now - timedelta(days=days),
               PlaybackSession.started_at <= now]
    scope = owner_scope(current_user)
    if scope is not None:
        filters.append(Video.user_id == scope)
    if quality:
        filters.append(PlaybackSession.quality.in_(["2160p", "4K"]) if quality == "2160p"
                       else PlaybackSession.quality == quality)
    base = select(Video.id.label("video_id"), Video.title, Video.episode_number, Video.season_number,
                  PlaybackSession.is_completed, PlaybackSession.ip_hash, PlaybackSession.bytes_served,
                  PlaybackSession.quality).select_from(PlaybackSession).join(Video, PlaybackSession.video_id == Video.id).where(*filters).subquery()
    totals = select(base.c.video_id, base.c.title, base.c.episode_number, base.c.season_number,
        func.sum(case((base.c.is_completed.is_(True), 1), else_=0)).label("views"),
        func.count(distinct(base.c.ip_hash)).label("visitors"), func.coalesce(func.sum(base.c.bytes_served), 0).label("traffic"))\
        .group_by(base.c.video_id, base.c.title, base.c.episode_number, base.c.season_number).subquery()
    rows = (await db.execute(select(totals, func.count().over().label("total"))
        .order_by(totals.c.season_number, totals.c.episode_number, totals.c.video_id).offset((page-1)*25).limit(25))).all()
    by_quality = {}
    if rows:
        qrows = (await db.execute(select(base.c.video_id, base.c.quality,
            func.count().label("sessions"), func.coalesce(func.sum(base.c.bytes_served), 0).label("traffic"))
            .where(base.c.video_id.in_([r.video_id for r in rows])).group_by(base.c.video_id, base.c.quality))).all()
        for r in qrows:
            by_quality.setdefault(r.video_id, []).append({"quality": r.quality or "unknown", "sessions": r.sessions,
                                                         "traffic_bytes": int(r.traffic)})
    return {"page": page, "total": rows[0].total if rows else 0, "limit": 25, "items": [
        {"id": str(r.video_id), "title": r.title, "season": r.season_number, "episode": r.episode_number,
         "views": int(r.views), "visitors": int(r.visitors), "traffic_bytes": int(r.traffic),
         "traffic_formatted": _format_bytes(r.traffic), "qualities": by_quality.get(r.video_id, [])} for r in rows]}


@router.get("/overview")
async def get_analytics_overview(
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_owner_or_admin),
    ranking: str = "views",
) -> Dict[str, Any]:
    """Retrieve platform-wide analytics: views, unique visitors, quality usage, and bandwidth."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    accessible = select(Video.id).where(Video.trashed_at.is_(None))
    if owner_scope(current_user) is not None:
        accessible = accessible.where(Video.user_id == current_user.id)

    ranking = ranking if ranking in ("views", "traffic", "visitors") else "views"
    # 1. High-level KPIs
    # Unique visitors
    visitors_res = await db.execute(
        select(func.count(distinct(PlaybackSession.ip_hash)))
        .where(PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible))
    )
    unique_visitors = visitors_res.scalar() or 0

    # Total engaged views (sessions >= 10s or is_completed)
    views_res = await db.execute(
        select(func.count(PlaybackSession.id))
        .where(
            PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible),
            PlaybackSession.is_completed == True,
        )
    )
    engaged_views = views_res.scalar() or 0

    # Lifetime counters are separate from the requested period.
    total_video_views_res = await db.execute(
        select(func.coalesce(func.sum(Video.view_count), 0))
        .where(Video.id.in_(accessible))
    )
    lifetime_views = total_video_views_res.scalar() or 0
    display_views = engaged_views

    # Bandwidth served
    bw_res = await db.execute(
        select(func.coalesce(func.sum(PlaybackSession.bytes_served), 0))
        .where(PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible))
    )
    bandwidth_bytes = int(bw_res.scalar() or 0)
    video_bw_res = await db.execute(
        select(func.coalesce(func.sum(Video.bandwidth_bytes), 0))
        .where(Video.id.in_(accessible))
    )
    lifetime_bw = int(video_bw_res.scalar() or 0)
    display_bandwidth = bandwidth_bytes

    # Average watch duration
    dur_res = await db.execute(
        select(func.coalesce(func.avg(PlaybackSession.duration_seconds), 0.0))
        .where(PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible), PlaybackSession.duration_seconds > 0)
    )
    avg_duration = float(dur_res.scalar() or 0.0)

    # 2. Quality Distribution & Top Quality
    quality_stmt = (
        select(
            PlaybackSession.quality,
            func.count(PlaybackSession.id).label("count")
        )
        .where(
            PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible),
            PlaybackSession.quality.isnot(None)
        )
        .group_by(PlaybackSession.quality)
        .order_by(desc("count"))
    )
    quality_rows = (await db.execute(quality_stmt)).all()
    total_quality_samples = sum(r[1] for r in quality_rows) if quality_rows else 0
    quality_distribution = []
    top_quality = None
    if quality_rows:
        for q, cnt in quality_rows:
            pct = round((cnt / total_quality_samples) * 100.0, 1) if total_quality_samples > 0 else 0.0
            quality_distribution.append({
                "quality": q or "Auto",
                "count": cnt,
                "percentage": pct,
            })
    # 3. Referrer Domains (which external sites embed the player)
    ref_stmt = (
        select(
            PlaybackSession.referrer_domain,
            func.count(PlaybackSession.id).label("count")
        )
        .where(
            PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible),
            PlaybackSession.referrer_domain.isnot(None),
            PlaybackSession.referrer_domain != ""
        )
        .group_by(PlaybackSession.referrer_domain)
        .order_by(desc("count"))
        .limit(10)
    )
    ref_rows = (await db.execute(ref_stmt)).all()
    total_ref_samples = sum(r[1] for r in ref_rows) if ref_rows else 0
    referrer_domains = []
    for dom, cnt in ref_rows:
        pct = round((cnt / total_ref_samples) * 100.0, 1) if total_ref_samples > 0 else 0.0
        referrer_domains.append({
            "domain": dom,
            "views": cnt,
            "percentage": pct,
        })

    # 4. Device Type Distribution
    dev_stmt = (
        select(
            PlaybackSession.device_type,
            func.count(PlaybackSession.id).label("count")
        )
        .where(
            PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible),
            PlaybackSession.device_type.isnot(None)
        )
        .group_by(PlaybackSession.device_type)
        .order_by(desc("count"))
    )
    dev_rows = (await db.execute(dev_stmt)).all()
    total_dev = sum(r[1] for r in dev_rows) if dev_rows else 0
    device_distribution = {}
    for dev, cnt in dev_rows:
        device_distribution[dev or "desktop"] = {
            "count": cnt,
            "percentage": round((cnt / total_dev) * 100.0, 1) if total_dev > 0 else 0.0
        }

    # Period totals and lifetime totals are deliberately separate.
    period = select(
        PlaybackSession.video_id.label("vid"),
        func.sum(case((PlaybackSession.is_completed.is_(True), 1), else_=0)).label("views"),
        func.sum(PlaybackSession.bytes_served).label("bytes"),
        func.count(distinct(PlaybackSession.ip_hash)).label("visitors"),
    ).where(PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.video_id.in_(accessible)).group_by(PlaybackSession.video_id).subquery()
    highest = (select(VideoRendition.quality_label)
               .where(VideoRendition.video_id == Video.id, VideoRendition.is_ready.is_(True))
               .order_by(VideoRendition.resolution_height.desc()).limit(1).scalar_subquery())
    top_vids_stmt = select(
        Video.id, Video.title, Video.series_name, Video.episode_number, Video.share_id,
        func.coalesce(period.c.views, 0), func.coalesce(period.c.bytes, 0),
        Video.view_count, Video.bandwidth_bytes, period.c.visitors, highest,
    ).outerjoin(period, period.c.vid == Video.id).where(Video.trashed_at.is_(None))
    if owner_scope(current_user) is not None:
        top_vids_stmt = top_vids_stmt.where(Video.user_id == current_user.id)
    metric = {"views": period.c.views, "traffic": period.c.bytes, "visitors": period.c.visitors}[ranking]
    top_vids_stmt = top_vids_stmt.where(period.c.vid.is_not(None)).order_by(
        desc(metric), desc(period.c.bytes), Video.id).limit(15)
    top_vids = (await db.execute(top_vids_stmt)).all()
    ready_quality = select(VideoRendition.quality_label).join(Video).where(VideoRendition.is_ready.is_(True), Video.trashed_at.is_(None))
    if owner_scope(current_user) is not None:
        ready_quality = ready_quality.where(Video.user_id == current_user.id)
    top_quality = (await db.execute(ready_quality.order_by(VideoRendition.resolution_height.desc()).limit(1))).scalar_one_or_none()
    videos_data = []
    for vid in top_vids:
        v_id, v_title, v_series, v_ep, v_share, v_views, v_bw, v_lifetime_views, v_lifetime_bw, v_vis, v_top_q = vid
        videos_data.append({
            "id": str(v_id),
            "title": v_title,
            "series_name": v_series or "عام",
            "episode_number": v_ep,
            "share_id": v_share or "",
            "embed_url": f"{settings.PUBLIC_BASE_URL.rstrip('/')}/embed/{v_share}" if v_share else "",
            "views": int(v_views or 0),
            "lifetime_views": int(v_lifetime_views or 0),
            "lifetime_bandwidth_bytes": int(v_lifetime_bw or 0),
            "visitors": int(v_vis),
            "bandwidth_bytes": int(v_bw or 0),
            "bandwidth_formatted": _format_bytes(v_bw or 0),
            "top_quality": v_top_q,
        })

    # Equal intervals anchored to the same rolling window as the KPI cards.
    slots = 24 if days == 1 else min(days, 30)
    step = (now - cutoff) / slots
    slot = func.floor((func.extract("epoch", PlaybackSession.started_at) - cutoff.timestamp()) / step.total_seconds())
    timeline = [{"start": (cutoff + step * i).isoformat(), "views": 0, "bytes": 0} for i in range(slots)]
    samples = (await db.execute(
        select(slot, func.count(PlaybackSession.id).filter(PlaybackSession.is_completed.is_(True)),
               func.sum(PlaybackSession.bytes_served))
        .where(PlaybackSession.video_id.in_(accessible), PlaybackSession.started_at.between(cutoff, now))
        .group_by(slot)
    )).all()
    for index, count, volume in samples:
        entry = timeline[max(0, min(slots - 1, int(index)))]
        entry["views"] += count
        entry["bytes"] += int(volume or 0)

    return {
        "period_days": days,
        "timeline": timeline,
        "popular_quality": quality_distribution[0]["quality"] if quality_distribution else None,
        "kpis": {
            "views": int(display_views),
            "lifetime_views": int(lifetime_views),
            "lifetime_bandwidth_bytes": int(lifetime_bw),
            "unique_visitors": int(unique_visitors),
            "bandwidth_bytes": int(display_bandwidth),
            "bandwidth_formatted": _format_bytes(display_bandwidth),
            "avg_duration_seconds": round(avg_duration, 1),
            "avg_duration_formatted": _format_duration(avg_duration),
            "top_quality": top_quality,
        },
        "quality_distribution": quality_distribution,
        "referrer_domains": referrer_domains,
        "device_distribution": device_distribution,
        "top_videos": videos_data,
    }


@router.get("/video/{video_id}")
async def get_video_analytics(
    video_id: str,
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_owner_or_admin),
) -> Dict[str, Any]:
    """Retrieve detailed analytics for a single specific video/episode."""
    try:
        vid_uuid = uuid.UUID(video_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="معرف الفيديو غير صالح")

    video = (await db.execute(select(Video).where(Video.id == vid_uuid))).scalar_one_or_none()
    require_video_owner(video, current_user)

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    # Unique visitors
    vis_res = await db.execute(
        select(func.count(distinct(PlaybackSession.ip_hash)))
        .where(PlaybackSession.video_id == vid_uuid, PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now)
    )
    unique_vis = vis_res.scalar() or 0

    # Engaged views
    views_res = await db.execute(
        select(func.count(PlaybackSession.id))
        .where(
            PlaybackSession.video_id == vid_uuid,
            PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now,
            PlaybackSession.is_completed == True,
        )
    )
    engaged_views = views_res.scalar() or 0

    # Average duration
    dur_res = await db.execute(
        select(func.coalesce(func.avg(PlaybackSession.duration_seconds), 0.0))
        .where(
            PlaybackSession.video_id == vid_uuid,
            PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now,
            PlaybackSession.duration_seconds > 0,
        )
    )
    avg_duration = float(dur_res.scalar() or 0.0)

    # Qualities
    q_rows = (await db.execute(
        select(PlaybackSession.quality, func.count(PlaybackSession.id).label("c"))
        .where(PlaybackSession.video_id == vid_uuid, PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now, PlaybackSession.quality.isnot(None))
        .group_by(PlaybackSession.quality)
        .order_by(desc("c"))
    )).all()
    tot_q = sum(r[1] for r in q_rows) if q_rows else 0
    qualities = [{"quality": r[0] or "Auto", "count": r[1], "percentage": round((r[1] / tot_q) * 100, 1) if tot_q else 0} for r in q_rows]

    # Referrers
    ref_rows = (await db.execute(
        select(PlaybackSession.referrer_domain, func.count(PlaybackSession.id).label("c"))
        .where(
            PlaybackSession.video_id == vid_uuid,
            PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now,
            PlaybackSession.referrer_domain.isnot(None),
            PlaybackSession.referrer_domain != "",
        )
        .group_by(PlaybackSession.referrer_domain)
        .order_by(desc("c"))
        .limit(10)
    )).all()
    tot_ref = sum(r[1] for r in ref_rows) if ref_rows else 0
    referrers = [{"domain": r[0], "views": r[1], "percentage": round((r[1] / tot_ref) * 100, 1) if tot_ref else 0} for r in ref_rows]

    period_bytes = int((await db.execute(select(func.coalesce(func.sum(PlaybackSession.bytes_served), 0)).where(PlaybackSession.video_id == vid_uuid, PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= now))).scalar() or 0)
    return {
        "video": {
            "id": str(video.id),
            "title": video.title,
            "series_name": video.series_name or "عام",
            "episode_number": video.episode_number,
            "share_id": video.share_id,
            "embed_url": f"{settings.PUBLIC_BASE_URL.rstrip('/')}/embed/{video.share_id}" if video.share_id else "",
            "views": engaged_views,
            "lifetime_views": video.view_count,
            "lifetime_bandwidth_bytes": video.bandwidth_bytes,
            "unique_visitors": unique_vis,
            "bandwidth_bytes": period_bytes,
            "bandwidth_formatted": _format_bytes(period_bytes),
            "avg_duration_formatted": _format_duration(avg_duration),
        },
        "qualities": qualities,
        "referrers": referrers,
    }


@router.get("/geography")
async def get_geography_analytics(
    request: Request,
    response: Response,
    days: int = Query(default=30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_owner_or_admin),
) -> Dict[str, Any]:
    """Country-level counts only; no raw addresses are stored or returned."""
    response.headers["Cache-Control"] = "no-store"
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    query = (
        select(PlaybackSession.country_code, func.count(PlaybackSession.id)).join(Video, Video.id == PlaybackSession.video_id)
        .where(PlaybackSession.started_at >= cutoff, PlaybackSession.started_at <= datetime.now(timezone.utc), PlaybackSession.country_code.is_not(None), Video.trashed_at.is_(None))
        .group_by(PlaybackSession.country_code)
        .order_by(desc(func.count(PlaybackSession.id)))
    )
    scope = owner_scope(current_user)
    if scope is not None:
        query = query.where(Video.user_id == scope)
    rows = (await db.execute(query)).all()
    return {"countries": {code: int(count) for code, count in rows}, "known_sessions": sum(int(row[1]) for row in rows), "source_ready": trusted_country_code(request) is not None}


@router.get("/geo-policy")
async def read_geo_policy(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
    current_user=Depends(require_owner_or_admin),
):
    response.headers["Cache-Control"] = "no-store"
    return {**(await get_geo_policy(db, redis_conn)), "source_ready": trusted_country_code(request) is not None}


@router.put("/geo-policy", dependencies=[Depends(check_csrf_protection)])
async def update_geo_policy(
    payload: GeoPolicyPayload,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
    current_user=Depends(require_owner_or_admin),
):
    response.headers["Cache-Control"] = "no-store"
    if payload.enabled and trusted_country_code(request) is None:
        raise HTTPException(status_code=409, detail="Cloudflare country header is unavailable through the trusted proxy")
    codes = [code.strip().upper() for code in payload.blocked_countries]
    if any(not _COUNTRY_CODE.fullmatch(code) or code in {"XX", "T1"} for code in codes):
        raise HTTPException(status_code=422, detail="Use valid two-letter country codes")
    policy = {"enabled": payload.enabled, "blocked_countries": sorted(set(codes))}
    row = await db.get(SystemSetting, GEO_POLICY_KEY)
    encoded = json.dumps(policy, separators=(",", ":"))
    if row is None:
        db.add(SystemSetting(key=GEO_POLICY_KEY, value=encoded, description="Country playback access policy"))
    else:
        row.value = encoded
    await db.commit()
    await redis_conn.delete(GEO_POLICY_CACHE_KEY)
    return policy
