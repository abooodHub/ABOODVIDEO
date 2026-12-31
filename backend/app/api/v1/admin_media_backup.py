"""Read-only owner export for local media backups."""
import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.user import UserRole
from app.models.video import Video, VideoStatus, VideoSubtitle
from app.security.api_key import get_current_api_key
from app.services import media_backup

router = APIRouter(prefix='/admin/media-backup', tags=['Media Backup'])


async def owner_key(key=Depends(get_current_api_key)):
    if key.scopes != ['media-backup:read'] or key.user.role != UserRole.OWNER or not key.user.is_active:
        raise HTTPException(403, 'A dedicated active owner media backup key is required')
    return key


@router.get('/videos')
async def videos(response: Response, after: UUID | None = None, limit: int = Query(50, ge=1, le=100),
                 _key=Depends(owner_key), db: AsyncSession = Depends(get_db)):
    response.headers['Cache-Control'] = 'no-store'
    query = select(Video).where(Video.trashed_at.is_(None), Video.status == VideoStatus.READY).order_by(Video.id).limit(limit + 1)
    if after:
        query = query.where(Video.id > after)
    rows = (await db.scalars(query)).all()
    return {'items': [{'id': str(v.id), 'title': v.title, 'generation': str(v.active_generation_id) if v.active_generation_id else None}
                      for v in rows[:limit]], 'next': str(rows[limit-1].id) if len(rows) > limit else None}


async def load_video(db, video_id):
    video = await db.scalar(select(Video).where(Video.id == video_id, Video.trashed_at.is_(None), Video.status == VideoStatus.READY))
    if not video:
        raise HTTPException(404, 'Video unavailable')
    subs = (await db.scalars(select(VideoSubtitle).where(VideoSubtitle.video_id == video.id))).all()
    return video, subs


@router.get('/videos/{video_id}')
async def manifest(video_id: UUID, response: Response, _key=Depends(owner_key), db: AsyncSession = Depends(get_db)):
    video, subs = await load_video(db, video_id)
    response.headers['Cache-Control'] = 'no-store'
    return await asyncio.to_thread(media_backup.inventory, video, subs)


@router.get('/videos/{video_id}/file')
async def download(video_id: UUID, name: str = Query(min_length=1, max_length=240),
                   version: str = Query(pattern=r'^[a-f0-9]{64}$'), _key=Depends(owner_key), db: AsyncSession = Depends(get_db)):
    video, subs = await load_video(db, video_id)
    path = await asyncio.to_thread(media_backup.resolve_file, video, name, subs)
    if not path:
        raise HTTPException(404, 'Media file unavailable')
    info = await asyncio.to_thread(media_backup.file_info, name, path)
    if info['version'] != version:
        raise HTTPException(409, 'Media changed; refresh the manifest')
    digest = await asyncio.to_thread(media_backup.checksum, path)
    if (await asyncio.to_thread(media_backup.file_info, name, path))['version'] != version:
        raise HTTPException(409, 'Media changed during verification')
    return FileResponse(path, media_type='application/octet-stream', headers={
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        'X-Content-SHA256': digest, 'ETag': '"' + version + '"'})
