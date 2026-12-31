"""Administrative viewer protection policy and sharing alerts."""
import json
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.redis import get_cache_client
from app.models.setting import SystemSetting
from app.models.user import User
from app.security.auth import require_owner_or_admin, require_permission, Permission, record_audit_log
from app.security.csrf import check_csrf_protection
from app.security.viewer_protection import POLICY_KEY, get_policy
from app.security.segment_pacing import POLICY_CACHE_KEY
from app.core.redis import get_session_client

router = APIRouter(prefix="/admin/viewer-protection", tags=["Viewer Protection"],
                   dependencies=[Depends(require_owner_or_admin), Depends(check_csrf_protection)])


class Policy(BaseModel):
    segment_pacing: bool = True
    watermark: bool = False
    sharing_alerts: bool = True
    device_threshold: int = Field(default=5, ge=3, le=30)


@router.get("")
async def read_policy(response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return await get_policy(db)


@router.put("")
async def update_policy(payload: Policy, response: Response, actor: User = Depends(require_permission(Permission.SETTINGS_WRITE)),
                        db: AsyncSession = Depends(get_db)):
    row = await db.get(SystemSetting, POLICY_KEY)
    if row is None:
        db.add(SystemSetting(key=POLICY_KEY, value=payload.model_dump_json(), description="Viewer protection policy"))
    else:
        row.value = payload.model_dump_json()
    await record_audit_log(db=db, user_id=actor.id, action="VIEWER_PROTECTION_UPDATED",
                           target_entity="system_settings", target_id=POLICY_KEY, commit=True)
    try:
        await get_session_client().delete(POLICY_CACHE_KEY)
    except RedisError:
        pass  # The cached policy expires within 15 seconds.
    response.headers["Cache-Control"] = "no-store"
    return payload


@router.get("/alerts")
async def alerts(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        entries = await get_cache_client().lrange("security:sharing-alerts", 0, 99)
    except RedisError:
        raise HTTPException(503, "Alert service unavailable")
    return [json.loads(entry) for entry in entries]


@router.get("/activity")
async def unusual_activity(response: Response, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select, func
    from datetime import datetime, timedelta, timezone
    from app.models.audit import AuditLog
    response.headers["Cache-Control"] = "no-store"
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = (await db.scalars(select(AuditLog).where(
        AuditLog.created_at >= since,
        AuditLog.action.in_(["ADMIN_NEW_DEVICE_LOGIN", "ADMIN_2FA_FAILED"])
    ).order_by(AuditLog.created_at.desc()).limit(50))).all()
    failures = await db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.created_at >= datetime.now(timezone.utc) - timedelta(minutes=15),
        AuditLog.action == "LOGIN_FAILED"
    ))
    return {"failed_logins_15m": int(failures or 0),
            "events": [{"action": r.action, "user_id": str(r.user_id) if r.user_id else None,
                        "at": r.created_at} for r in rows]}
