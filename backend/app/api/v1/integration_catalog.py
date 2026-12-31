"""Read-only catalogue for an explicitly authorized external viewing site."""
import hashlib
import re
import unicodedata
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.series import Series
from app.models.folder import Folder
from app.models.user import UserRole
from app.models.video import Video, VideoStatus, VideoVisibility
from app.models.setting import SystemSetting
from app.models.audit import AuditLog
from app.security.api_key import get_current_api_key
from app.security.auth import require_owner_or_admin
from app.security.csrf import check_csrf_protection
from app.services.site_protection import protection_key

router = APIRouter(prefix='/integrations', tags=['Site integration'])


def series_key(series_id, name):
    if series_id:
        return 'id:' + str(series_id)
    normalized = ' '.join(unicodedata.normalize('NFKC', name or '').casefold().split())
    return 'name:' + hashlib.sha256(normalized.encode()).hexdigest() if normalized else None


def legacy_title(title, episode):
    """Recognize numbered titles only when the episode number agrees with metadata."""
    if not title or not episode or episode < 1:
        return None
    match = re.fullmatch(r'\s*(.+?)\s*[-–—]\s*(\d{1,5})\s*(?:\[[^\]]{1,30}\])?\s*', title)
    if not match or int(match[2]) != episode:
        return None
    name = re.sub(r'^\s*\d{1,5}\s*[-–—]\s*', '', match[1]).strip()
    return name if 2 <= len(name) <= 150 else None


async def catalog_owner(key=Depends(get_current_api_key)):
    if key.scopes != ['catalog:link'] or key.user.role != UserRole.OWNER or not key.user.is_active:
        raise HTTPException(403, 'A dedicated active owner catalogue key is required')
    return key


@router.get('/catalog')
async def catalog(response: Response, after: UUID | None = None, limit: int = Query(200, ge=1, le=500),
                  key=Depends(catalog_owner), db: AsyncSession = Depends(get_db)):
    response.headers['Cache-Control'] = 'private, no-store'
    stmt = (select(Video, Series.title, Folder).outerjoin(Series, Video.series_id == Series.id)
            .outerjoin(Folder, and_(Video.folder_id == Folder.id, Folder.user_id == key.user_id,
                                    Folder.trashed_at.is_(None)))
            .where(Video.status == VideoStatus.READY, Video.trashed_at.is_(None), Series.trashed_at.is_(None),
                   Video.is_test_content.is_(False), Video.share_revoked.is_(False),
                   Video.share_id.is_not(None), Video.visibility.in_([VideoVisibility.UNLISTED, VideoVisibility.PUBLIC]),
                   Video.user_id == key.user_id)
            .order_by(Video.id).limit(limit + 1))
    if after:
        stmt = stmt.where(Video.id > after)
    rows = (await db.execute(stmt)).all()
    items = []
    for video, title, folder in rows[:limit]:
        name = title or video.series_name or legacy_title(video.title, video.episode_number)
        folder_key = 'folder:' + str(folder.id) if folder else None
        sid = series_key(video.series_id, name) or folder_key
        name = name or (folder.name if folder else None)
        if (not sid or not name or not video.episode_number or video.episode_number < 1
                or not re.fullmatch(r'[A-Za-z0-9_-]+', video.share_id or '')):
            continue
        items.append({'video_id': str(video.id), 'series_key': sid, 'series_title': name,
                      'season': video.season_number or 1, 'episode': video.episode_number,
                      'title': video.title, 'share_id': video.share_id,
                      'inferred_series': not bool(title or video.series_name),
                      'folder_key': folder_key, 'folder_title': folder.name if folder else None})
    return {'items': items, 'next': str(rows[limit-1][0].id) if len(rows) > limit else None}


class Protect(BaseModel):
    video_ids: list[UUID] = Field(min_length=1, max_length=500)
    confirm: str = Field(pattern='^PROTECT$')


@router.post('/protect')
async def protect(payload: Protect, key=Depends(catalog_owner), db: AsyncSession = Depends(get_db)):
    ids = set(payload.video_ids)
    if len(ids) != len(payload.video_ids): raise HTTPException(422, 'Duplicate videos')
    videos = (await db.scalars(select(Video).where(Video.id.in_(ids), Video.user_id == key.user_id,
        Video.status == VideoStatus.READY, Video.trashed_at.is_(None), Video.share_revoked.is_(False),
        Video.share_id.is_not(None), Video.visibility.in_([VideoVisibility.UNLISTED, VideoVisibility.PUBLIC]))
        .with_for_update())).all()
    if len(videos) != len(ids): raise HTTPException(409, 'Catalogue changed')
    for video in videos:
        name = protection_key(video.id)
        if not await db.get(SystemSetting, name):
            db.add(SystemSetting(key=name, value='true', description='OK Donghua signed playback required'))
            db.add(AuditLog(user_id=key.user_id, action='SITE_PLAYBACK_PROTECTED', target_entity='video',
                            target_id=str(video.id), metadata_json={'provider': 'ok-donghua'}))
    await db.commit()
    return {'protected': len(videos)}


class Unprotect(BaseModel):
    confirm: str = Field(pattern='^UNPROTECT$')


@router.post('/protection/{video_id}/remove', dependencies=[Depends(check_csrf_protection)])
async def unprotect(video_id: UUID, payload: Unprotect, user=Depends(require_owner_or_admin),
                    db: AsyncSession = Depends(get_db)):
    if user.role != UserRole.OWNER: raise HTTPException(403, 'Owner required')
    video = await db.scalar(select(Video).where(Video.id == video_id, Video.user_id == user.id).with_for_update())
    if not video: raise HTTPException(404)
    row = await db.get(SystemSetting, protection_key(video_id))
    if row:
        await db.delete(row)
        db.add(AuditLog(user_id=user.id, action='SITE_PLAYBACK_UNPROTECTED', target_entity='video',
                        target_id=str(video_id), metadata_json={'provider': 'ok-donghua'}))
        await db.commit()
    return {'removed': bool(row), 'environment_policy_unchanged': True}
