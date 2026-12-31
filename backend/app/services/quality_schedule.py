"""Persist explicitly approved quality removals and revalidate before execution."""
import json
import hashlib
import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from app.models.setting import SystemSetting
from app.models.user import User, UserRole
from app.models.video import Video
from fastapi import HTTPException
from app.services.series_quality_delete import build_plan, plan_digest, remove_plan

PREFIX = 'quality_removal_schedule:'


async def preview(db, ids, qualities, lock=False):
    found = set((await db.scalars(select(Video.id).where(Video.id.in_(ids), Video.trashed_at.is_(None)))).all())
    if found != set(ids):
        raise HTTPException(404, 'بعض الفيديوهات غير موجودة')
    plan, skipped = await build_plan(db, None, set(qualities), video_ids=ids, lock=lock)
    def fingerprint():
        h = hashlib.sha256(plan_digest(plan).encode())
        for _, directory, _ in sorted(plan, key=lambda x: str(x[1])):
            for path in sorted(directory.iterdir()):
                stat = path.stat()
                h.update(f'{path.name}:{stat.st_size}:{stat.st_mtime_ns}\n'.encode())
        return h.hexdigest()
    digest = await asyncio.to_thread(fingerprint)
    return plan, {'count': len(plan), 'skipped': skipped, 'bytes': sum(x[2] for x in plan), 'digest': digest}


async def execute_due(db, now=None):
    now = now or datetime.now(timezone.utc)
    rows = (await db.scalars(select(SystemSetting).where(SystemSetting.key.like(PREFIX + '%'))
                            .with_for_update(skip_locked=True))).all()
    for row in rows:
        data = json.loads(row.value)
        if data['status'] != 'pending' or datetime.fromisoformat(data['due']) > now:
            continue
        user = await db.get(User, uuid.UUID(data['user_id']))
        if not user or not user.is_active or user.role != UserRole.OWNER:
            data['status'] = 'rejected'
        else:
            ids = [uuid.UUID(x) for x in data['video_ids']]
            try:
                plan, result = await preview(db, ids, data['qualities'], lock=True)
            except (HTTPException, OSError):
                data['status'] = 'needs_review'
                row.value = json.dumps(data)
                continue
            if result['skipped'] or not plan or result['digest'] != data['digest']:
                data['status'] = 'needs_review'
            else:
                data['status'] = 'completed'
                row.value = json.dumps(data)
                await remove_plan(db, plan, actor=user, action='SCHEDULED_QUALITY_REMOVED')
                # The commit releases locks; process at most one removal per tick.
                return
        row.value = json.dumps(data)
    await db.commit()
