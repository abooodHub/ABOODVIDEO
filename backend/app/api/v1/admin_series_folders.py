"""Preview and organize direct folder videos into a series without moving files."""
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from app.core.database import get_db
from app.models.folder import Folder
from app.models.series import Series, Season
from app.models.share import Share
from app.models.video import Video, VideoStatus, VideoVisibility
from app.security.auth import require_owner_or_admin, record_audit_log
from app.security.csrf import check_csrf_protection
from app.security.ownership import owner_scope

router = APIRouter(prefix='/admin/series-folders', tags=['Series folders'],
                   dependencies=[Depends(require_owner_or_admin), Depends(check_csrf_protection)])


class FolderPlan(BaseModel):
    folder_id: UUID
    title: str = Field(min_length=1, max_length=150)


class FolderApply(FolderPlan):
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    confirm: bool


async def get_folder(db, folder_id, user, lock=False):
    stmt = select(Folder).where(Folder.id == folder_id, Folder.trashed_at.is_(None))
    if owner_scope(user) is not None:
        stmt = stmt.where(Folder.user_id == user.id)
    if lock:
        stmt = stmt.with_for_update()
    folder = await db.scalar(stmt)
    if not folder:
        raise HTTPException(404, 'Ø§Ù„Ù…Ø¬Ù„Ø¯ ØºÙŠØ± Ù…ÙˆØ¬ÙˆØ¯')
    return folder


def plan_rows(videos):
    slots = Counter((v.season_number or 1, v.episode_number) for v in videos
                    if not v.series_id and not v.series_name and v.episode_number and v.episode_number > 0)
    rows = []
    for v in videos:
        season, episode = v.season_number or 1, v.episode_number
        reason = ('Ù…Ø±ØªØ¨Ø· Ø¨Ù…Ø³Ù„Ø³Ù„' if v.series_id or v.series_name else
                  'Ø±Ù‚Ù… Ø­Ù„Ù‚Ø© ØºÙŠØ± ØµØ§Ù„Ø­' if not episode or episode < 1 or season < 1 else
                  'Ø±Ù‚Ù… Ø­Ù„Ù‚Ø© Ù…ÙƒØ±Ø±' if slots[(season, episode)] > 1 else None)
        rows.append({'id': str(v.id), 'title': v.title, 'season': season, 'episode': episode,
                     'reason': reason})
    return rows


async def make_plan(db, user, payload, lock=False):
    title = payload.title.strip()
    if not title:
        raise HTTPException(422, 'Ø§Ø³Ù… Ø§Ù„Ù…Ø³Ù„Ø³Ù„ Ù…Ø·Ù„ÙˆØ¨')
    folder = await get_folder(db, payload.folder_id, user, lock)
    stmt = select(Video).where(Video.folder_id == folder.id, Video.user_id == folder.user_id,
                               Video.trashed_at.is_(None)).order_by(Video.id)
    if lock:
        stmt = stmt.with_for_update()
    videos = (await db.scalars(stmt)).all()
    rows = plan_rows(videos)
    existing = await db.scalar(select(Series.id).where(Series.owner_id == folder.user_id,
        Series.trashed_at.is_(None), func.lower(Series.title) == title.lower()))
    # The index also uses video series_name for older records.
    legacy = await db.scalar(select(Video.id).where(Video.user_id == folder.user_id,
        Video.trashed_at.is_(None), func.lower(Video.series_name) == title.lower()).limit(1))
    conflict = bool(existing or legacy)
    digest = hashlib.sha256(json.dumps([str(folder.id), title, rows, conflict],
        ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return folder, videos, {'rows': rows, 'title': title, 'name_conflict': conflict, 'digest': digest}


@router.get('')
async def list_folders(db=Depends(get_db), user=Depends(require_owner_or_admin)):
    stmt = (select(Folder.id, Folder.name, func.count(Video.id)).join(Video, Video.folder_id == Folder.id)
            .where(Folder.trashed_at.is_(None), Video.user_id == Folder.user_id,
                   Video.trashed_at.is_(None), Video.series_id.is_(None),
                   (Video.series_name.is_(None) | (Video.series_name == '')))
            .group_by(Folder.id, Folder.name).order_by(Folder.name))
    if owner_scope(user) is not None:
        stmt = stmt.where(Folder.user_id == user.id)
    return [{'id': str(id), 'name': name, 'unassigned': count} for id, name, count in (await db.execute(stmt)).all()]


@router.get('/share-target')
async def share_target(response: Response, name: str = Query(min_length=1, max_length=150),
                       db=Depends(get_db), user=Depends(require_owner_or_admin)):
    """Only return links owned by the current account and already eligible for embedding."""
    response.headers['Cache-Control'] = 'private, no-store'
    matches = (await db.scalars(select(Series).where(Series.owner_id == user.id,
        Series.title == name, Series.trashed_at.is_(None)))).all()
    videos = (await db.scalars(select(Video).where(Video.user_id == user.id, Video.series_name == name,
        Video.trashed_at.is_(None), Video.status == VideoStatus.READY, Video.is_test_content.is_(False),
        Video.share_revoked.is_(False), Video.visibility.in_([VideoVisibility.UNLISTED, VideoVisibility.PUBLIC]))
        .order_by(Video.season_number, Video.episode_number, Video.id))).all()
    episodes = [{'id': str(v.id), 'title': v.title, 'season': v.season_number or 1,
                 'episode': v.episode_number, 'embed_path': '/embed/' + v.share_id}
                for v in videos if v.share_id and re.fullmatch(r'[A-Za-z0-9_-]+', v.share_id)]
    seasons = []
    if len(matches) == 1:
        seasons = [{'id':str(s.id), 'number':s.season_number} for s in (await db.scalars(
            select(Season).where(Season.series_id == matches[0].id, Season.trashed_at.is_(None))
            .order_by(Season.season_number))).all()]
    return {'series_id': str(matches[0].id) if len(matches) == 1 else None, 'episodes': episodes, 'seasons': seasons}


@router.post('/share-create/{series_id}')
async def share_create(series_id: UUID, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    from app.services.drive_service import DriveService
    series = await db.scalar(select(Series).where(Series.id == series_id, Series.owner_id == user.id,
        Series.trashed_at.is_(None)).with_for_update())
    if not series:
        raise HTTPException(404, 'Ø§Ù„Ù…Ø³Ù„Ø³Ù„ ØºÙŠØ± Ù…ÙˆØ¬ÙˆØ¯')
    existing = await db.scalar(select(Share).where(Share.owner_id == user.id, Share.target_type == 'series',
        Share.target_id == series.id, Share.revoked_at.is_(None),
        or_(Share.expires_at.is_(None), Share.expires_at > datetime.now(timezone.utc)))
        .order_by(Share.created_at.desc()).limit(1))
    if existing and existing.is_active:
        share = existing
    else:
        share = await DriveService.create_share(db, user.id, 'series', series.id, allow_download=False)
    return {'share_url': '/preview/share/' + share.token, 'password_required': bool(share.password_hash)}


@router.post('/preview')
async def preview(payload: FolderPlan, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    return (await make_plan(db, user, payload))[2]


@router.post('/apply')
async def apply(payload: FolderApply, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    if not payload.confirm:
        raise HTTPException(422, 'ÙŠÙ„Ø²Ù… ØªØ£ÙƒÙŠØ¯ Ø§Ù„Ø¥Ù†Ø´Ø§Ø¡')
    folder, videos, plan = await make_plan(db, user, payload, lock=True)
    if plan['digest'] != payload.digest:
        raise HTTPException(409, 'ØªØºÙŠØ±Øª Ø¨ÙŠØ§Ù†Ø§Øª Ø§Ù„Ù…Ø¬Ù„Ø¯ØŒ Ø£Ø¹Ø¯ Ø§Ù„Ù…Ø¹Ø§ÙŠÙ†Ø©')
    if plan['name_conflict']:
        raise HTTPException(409, 'ÙŠÙˆØ¬Ø¯ Ù…Ø³Ù„Ø³Ù„ Ø¨Ù‡Ø°Ø§ Ø§Ù„Ø§Ø³Ù…ØŒ Ø§Ø®ØªØ± Ø§Ø³Ù…Ù‹Ø§ Ø¢Ø®Ø±')
    selected = [v for v, row in zip(videos, plan['rows']) if not row['reason']]
    if not selected:
        raise HTTPException(409, 'Ù„Ø§ ØªÙˆØ¬Ø¯ Ø­Ù„Ù‚Ø§Øª Ù‚Ø§Ø¨Ù„Ø© Ù„Ù„Ø±Ø¨Ø·')
    series = Series(owner_id=folder.user_id, title=plan['title'], parent_folder_id=folder.id)
    db.add(series)
    await db.flush()
    seasons = {}
    for video in selected:
        number = video.season_number or 1
        if number not in seasons:
            season = Season(series_id=series.id, season_number=number, display_name=f'Ø§Ù„Ù…ÙˆØ³Ù… {number}', sort_order=number)
            db.add(season)
            await db.flush()
            seasons[number] = season
        video.series_id, video.season_id = series.id, seasons[number].id
        video.series_name, video.season_number = plan['title'], number
    await record_audit_log(db, 'SERIES_CREATED_FROM_FOLDER', user_id=user.id, target_entity='series',
                           target_id=str(series.id), metadata_json={'folder_id': str(folder.id), 'count': len(selected)})
    await db.commit()
    return {'series_id': str(series.id), 'title': plan['title'], 'linked': len(selected),
            'skipped': len(videos) - len(selected)}

class OrganizeEpisodes(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    ids: list[UUID] = Field(min_length=1, max_length=500)
    season: int | None = Field(default=None, ge=1, le=9999)
    start: int | None = Field(default=None, ge=1, le=99999)


@router.post('/organize')
async def organize(payload: OrganizeEpisodes, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    if payload.season is None and payload.start is None:
        raise HTTPException(422, 'حدد الموسم أو بداية الترقيم')
    ids = list(dict.fromkeys(payload.ids))
    if len(ids) != len(payload.ids) or (payload.start and payload.start + len(ids) - 1 > 99999):
        raise HTTPException(422, 'راجع التحديد والأرقام')
    rows = (await db.scalars(select(Video).where(Video.id.in_(ids), Video.user_id == user.id,
        Video.series_name == payload.name, Video.trashed_at.is_(None)).with_for_update())).all()
    if len(rows) != len(ids):
        raise HTTPException(404, 'بعض الحلقات غير متاحة')
    series_ids = {v.series_id for v in rows}
    if len(series_ids) != 1:
        raise HTTPException(409, 'حدد حلقات مسلسل واحد')
    sid = next(iter(series_ids))
    season = None
    if sid:
        series = await db.scalar(select(Series).where(Series.id == sid, Series.owner_id == user.id,
            Series.trashed_at.is_(None)).with_for_update())
        if not series:
            raise HTTPException(404, 'المسلسل غير متاح')
        if payload.season:
            season = await db.scalar(select(Season).where(Season.series_id == sid,
                Season.season_number == payload.season, Season.trashed_at.is_(None)))
            if not season:
                season = Season(series_id=sid, season_number=payload.season,
                    display_name=f'الموسم {payload.season}', sort_order=payload.season)
                db.add(season)
                await db.flush()
    mapping = {v.id: v for v in rows}
    for index, id in enumerate(ids):
        video = mapping[id]
        if payload.season:
            video.season_number = payload.season
            if season:
                video.season_id = season.id
        if payload.start:
            video.episode_number = payload.start + index
    await record_audit_log(db, 'EPISODES_ORGANIZED', user_id=user.id, target_entity='videos',
        metadata_json={'count': len(ids), 'season': payload.season, 'start': payload.start})
    await db.commit()
    return {'updated': len(ids)}

@router.post('/season-share/{season_id}')
async def season_share(season_id: UUID, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    from app.services.drive_service import DriveService
    season = await db.scalar(select(Season).join(Series, Season.series_id == Series.id).where(
        Season.id == season_id, Season.trashed_at.is_(None), Series.trashed_at.is_(None),
        Series.owner_id == user.id).with_for_update())
    if not season:
        raise HTTPException(404, 'الموسم غير متاح')
    existing = await db.scalar(select(Share).where(Share.owner_id == user.id,
        Share.target_type == 'season', Share.target_id == season_id, Share.revoked_at.is_(None),
        or_(Share.expires_at.is_(None), Share.expires_at > datetime.now(timezone.utc)))
        .order_by(Share.created_at.desc()).limit(1))
    share = existing if existing and existing.is_active else await DriveService.create_share(
        db, user.id, 'season', season_id, allow_download=False)
    return {'share_url': '/preview/share/' + share.token, 'password_required': bool(share.password_hash)}

class SelectedShare(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=50)

@router.post('/selection-share')
async def selection_share(payload: SelectedShare, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    from app.services.selected_share import encode_selection
    ids = list(dict.fromkeys(payload.ids))
    videos = (await db.scalars(select(Video).where(Video.id.in_(ids), Video.user_id == user.id,
        Video.trashed_at.is_(None), Video.status == VideoStatus.READY, Video.share_revoked.is_(False),
        Video.visibility.in_([VideoVisibility.UNLISTED, VideoVisibility.PUBLIC])))).all()
    if len(videos) != len(ids) or any(not v.share_id for v in videos):
        raise HTTPException(409, 'بعض الحلقات غير متاحة للمشاركة')
    from app.services.selected_share import token_digest
    from datetime import timedelta
    from uuid import uuid4
    token = encode_selection(user.id, ids)
    db.add(Share(owner_id=user.id, target_type='selection', target_id=uuid4(),
        token=token_digest(token), permission='VIEW_ONLY', allow_download=False,
        expires_at=datetime.now(timezone.utc) + timedelta(days=30)))
    await db.commit()
    return {'share_url': '/preview/selection/' + token, 'expires_days': 30}

@router.get('/selection-shares')
async def selection_shares(db=Depends(get_db), user=Depends(require_owner_or_admin)):
    rows = (await db.scalars(select(Share).where(Share.owner_id == user.id,
        Share.target_type == 'selection').order_by(Share.created_at.desc()).limit(100))).all()
    return [{'id':str(x.id), 'created_at':x.created_at.isoformat(), 'expires_at':x.expires_at.isoformat() if x.expires_at else None,
        'revoked':x.revoked_at is not None} for x in rows]

class RevokeSelection(BaseModel):
    url: str = Field(min_length=1, max_length=6500)

@router.post('/selection-revoke')
async def revoke_selection(payload: RevokeSelection, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    from app.services.selected_share import decode_selection, token_digest
    from uuid import uuid4
    token = payload.url.strip().split('/preview/selection/')[-1].split('?')[0]
    try:
        owner, _ = decode_selection(token)
    except (ValueError, TypeError, KeyError):
        raise HTTPException(404, 'الرابط غير صالح أو منتهٍ')
    if owner != user.id:
        raise HTTPException(404, 'الرابط غير متاح')
    digest = token_digest(token)
    row = await db.scalar(select(Share).where(Share.token == digest, Share.owner_id == user.id,
        Share.target_type == 'selection').with_for_update())
    if not row:
        row = Share(owner_id=user.id, target_type='selection', target_id=uuid4(), token=digest,
            permission='VIEW_ONLY', allow_download=False)
        db.add(row)
    row.revoked_at = datetime.now(timezone.utc)
    await db.commit()
    return {'revoked':True}

@router.post('/selection-shares/{share_id}/revoke')
async def revoke_selection_id(share_id: UUID, db=Depends(get_db), user=Depends(require_owner_or_admin)):
    row = await db.scalar(select(Share).where(Share.id == share_id, Share.owner_id == user.id,
        Share.target_type == 'selection').with_for_update())
    if not row:
        raise HTTPException(404, 'الرابط غير متاح')
    row.revoked_at = row.revoked_at or datetime.now(timezone.utc)
    await db.commit()
    return {'revoked':True}
