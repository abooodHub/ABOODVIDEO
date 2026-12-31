"""Preview, approve and cancel scheduled quality removals."""
import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.setting import SystemSetting
from app.models.user import UserRole
from app.security.auth import require_owner_or_admin
from app.security.csrf import check_csrf_protection
from app.services import quality_schedule
from app.services.quality_settings import QUALITY_ORDER

router = APIRouter(prefix='/admin/quality-schedules', tags=['Quality schedules'],
                   dependencies=[Depends(check_csrf_protection)])


async def owner(user=Depends(require_owner_or_admin)):
    if user.role != UserRole.OWNER:
        raise HTTPException(403, 'صلاحية المالك مطلوبة')
    return user


class Selection(BaseModel):
    video_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    qualities: list[str] = Field(min_length=1, max_length=6)
    digest: str | None = Field(None, pattern=r'^[a-f0-9]{64}$')
    due: datetime | None = None
    confirm: str | None = None


def validate(payload):
    if len(set(payload.video_ids)) != len(payload.video_ids) or set(payload.qualities) - set(QUALITY_ORDER):
        raise HTTPException(422, 'تحديد غير صالح')


@router.post('/preview')
async def preview(payload: Selection, _user=Depends(owner), db: AsyncSession = Depends(get_db)):
    validate(payload)
    _, result = await quality_schedule.preview(db, payload.video_ids, payload.qualities)
    return result


@router.post('')
async def schedule(payload: Selection, user=Depends(owner), db: AsyncSession = Depends(get_db)):
    validate(payload)
    now = datetime.now(timezone.utc)
    if not payload.due or payload.due.tzinfo is None or not now < payload.due <= now + timedelta(days=30):
        raise HTTPException(422, 'اختر موعدًا خلال 30 يومًا')
    _, result = await quality_schedule.preview(db, payload.video_ids, payload.qualities)
    if payload.confirm != 'DELETE' or payload.digest != result['digest'] or result['skipped'] or not result['count']:
        raise HTTPException(409, 'المعاينة تغيرت أو توجد عناصر غير مؤهلة')
    sid = str(uuid.uuid4())
    data = {'status': 'pending', 'due': payload.due.astimezone(timezone.utc).isoformat(), 'user_id': str(user.id),
            'video_ids': [str(x) for x in payload.video_ids], 'qualities': payload.qualities, 'digest': payload.digest,
            'count': result['count'], 'bytes': result['bytes']}
    db.add(SystemSetting(key=quality_schedule.PREFIX + sid, value=json.dumps(data)))
    await db.commit()
    return {'id': sid, **data}


@router.get('')
async def list_schedules(_user=Depends(owner), db: AsyncSession = Depends(get_db)):
    rows = (await db.scalars(select(SystemSetting).where(SystemSetting.key.like(quality_schedule.PREFIX + '%'))
                            .order_by(SystemSetting.updated_at.desc()).limit(100))).all()
    return {'items': [{'id': r.key.removeprefix(quality_schedule.PREFIX), **json.loads(r.value)} for r in rows]}


@router.post('/{schedule_id}/cancel')
async def cancel(schedule_id: uuid.UUID, _user=Depends(owner), db: AsyncSession = Depends(get_db)):
    row = await db.scalar(select(SystemSetting).where(SystemSetting.key == quality_schedule.PREFIX + str(schedule_id)).with_for_update())
    if not row: raise HTTPException(404, 'الجدولة غير موجودة')
    data = json.loads(row.value)
    if data['status'] != 'pending': raise HTTPException(409, 'الجدولة لم تعد معلقة')
    data['status'] = 'cancelled'; row.value = json.dumps(data)
    await db.commit()
    return {'cancelled': True}
