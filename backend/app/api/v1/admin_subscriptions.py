"""Administration API for subscription plans and playback policy."""
from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import settings
from app.models.audit import AuditLog
from app.models.subscription import SubscriptionPlan, UserSubscription
from app.models.user import User
from app.core.redis import get_redis
import redis.asyncio as aioredis
from app.security.playback_session import (
    _skey, invalidate_playback_authz_user, revoke_playback_session,
)
from app.security.auth import require_owner_or_admin
from app.security.csrf import check_csrf_protection

QUALITIES = ("360p", "480p", "720p", "1080p", "1440p", "2160p")
router = APIRouter(prefix="/admin/subscriptions", tags=["Admin Subscriptions"],
                   dependencies=[Depends(require_owner_or_admin), Depends(check_csrf_protection)])


class PlanUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=500)
    allowed_qualities: list[str] = Field(min_length=1, max_length=6)
    allowed_codecs: list[str] = Field(default_factory=lambda: ["h264", "h265"], min_length=1, max_length=2)
    allow_hdr: bool = False
    allow_dolby_vision: bool = False
    max_concurrent_streams: int = Field(ge=1, le=20)
    duration_days: Optional[int] = Field(default=None, ge=1, le=3650)
    is_active: bool = True

    @field_validator("allowed_qualities")
    @classmethod
    def valid_qualities(cls, values):
        if len(values) != len(set(values)) or any(v not in QUALITIES for v in values):
            raise ValueError("Invalid or duplicate quality")
        return sorted(values, key=QUALITIES.index)

    @field_validator("allowed_codecs")
    @classmethod
    def valid_codecs(cls, values):
        if len(values) != len(set(values)) or any(value not in {"h264", "h265"} for value in values):
            raise ValueError("Invalid or duplicate video codec")
        return sorted(values)


class PlanCreate(PlanUpdate):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,31}$")


class AssignSubscription(BaseModel):
    user_id: uuid.UUID
    plan_code: str = Field(min_length=2, max_length=32)
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    note: Optional[str] = Field(default=None, max_length=1000)


class ExtendSubscription(BaseModel):
    days: int = Field(ge=1, le=3650)


def _plan_json(plan: SubscriptionPlan) -> dict:
    return {"id": str(plan.id), "code": plan.code, "name": plan.name,
            "description": plan.description, "allowed_qualities": plan.allowed_qualities,
            "allowed_codecs": plan.allowed_codecs,
            "allow_hdr": plan.allow_hdr, "allow_dolby_vision": plan.allow_dolby_vision,
            "max_concurrent_streams": plan.max_concurrent_streams,
            "duration_days": plan.duration_days, "is_active": plan.is_active,
            "policy_version": plan.policy_version}


@router.get("/plans")
async def list_plans(response: Response, db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    plans = (await db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.code))).all()
    return {"plans": [_plan_json(p) for p in plans], "available_qualities": list(QUALITIES)}


@router.put("/plans/{code}")
async def update_plan(code: str, payload: PlanUpdate, response: Response,
                      actor: User = Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db),
                      redis_conn: aioredis.Redis = Depends(get_redis)):
    response.headers["Cache-Control"] = "no-store"
    plan = await db.scalar(select(SubscriptionPlan).where(
        SubscriptionPlan.code == code.upper()
    ).with_for_update())
    if not plan:
        raise HTTPException(404, "Plan not found")
    if plan.code == "FREE" and not payload.is_active:
        raise HTTPException(422, "The default FREE plan cannot be disabled")
    if payload.max_concurrent_streams > settings.PLAYBACK_MAX_CONCURRENT_SESSIONS:
        raise HTTPException(422, f"Plan concurrency cannot exceed the platform cap ({settings.PLAYBACK_MAX_CONCURRENT_SESSIONS})")
    affected_user_ids = (await db.scalars(select(UserSubscription.user_id).where(
        UserSubscription.plan_id == plan.id
    ).distinct())).all()
    if plan.code == "FREE":
        # FREE is the implicit entitlement for accounts without an active
        # subscription, so those users have no UserSubscription row to match.
        # Invalidate their snapshots too or an edited FREE plan could remain
        # effective until the short Redis snapshot TTL elapses.
        free_fallback_users = (await db.scalars(
            select(User.id).where(User.is_active.is_(True))
        )).all()
        affected_user_ids = list({*affected_user_ids, *free_fallback_users})
    before = _plan_json(plan)
    for field in payload.model_fields_set:
        setattr(plan, field, getattr(payload, field))
    plan.policy_version = (plan.policy_version or 0) + 1
    db.add(AuditLog(user_id=actor.id, action="subscription.plan.updated", target_entity="subscription_plan",
                    target_id=str(plan.id), metadata_json={"before": before, "after": _plan_json(plan)}))
    await db.commit()
    for user_id in affected_user_ids:
        await invalidate_playback_authz_user(redis_conn, str(user_id))
    return {"plan": _plan_json(plan)}


@router.post("/plans", status_code=201)
async def create_plan(payload: PlanCreate, response: Response,
                      actor: User = Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    code = payload.code.upper()
    if await db.scalar(select(SubscriptionPlan.id).where(SubscriptionPlan.code == code)):
        raise HTTPException(409, "Plan code already exists")
    if payload.max_concurrent_streams > settings.PLAYBACK_MAX_CONCURRENT_SESSIONS:
        raise HTTPException(422, f"Plan concurrency cannot exceed the platform cap ({settings.PLAYBACK_MAX_CONCURRENT_SESSIONS})")
    plan = SubscriptionPlan(
        code=code, name=payload.name, description=payload.description,
        allowed_qualities=payload.allowed_qualities, allow_hdr=payload.allow_hdr,
        allowed_codecs=payload.allowed_codecs,
        allow_dolby_vision=payload.allow_dolby_vision,
        max_concurrent_streams=payload.max_concurrent_streams,
        duration_days=payload.duration_days, is_active=payload.is_active, policy_version=1,
    )
    db.add(plan)
    db.add(AuditLog(user_id=actor.id, action="subscription.plan.created", target_entity="subscription_plan",
                    target_id=code, metadata_json={"plan": payload.model_dump()}))
    await db.commit()
    return {"plan": _plan_json(plan)}


@router.get("/members")
async def list_subscribers(response: Response, q: str = Query(default="", max_length=128),
                          status: str = Query(default="", max_length=16),
                          db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    stmt = (select(UserSubscription, User, SubscriptionPlan)
            .join(User, User.id == UserSubscription.user_id)
            .join(SubscriptionPlan, SubscriptionPlan.id == UserSubscription.plan_id))
    if q:
        needle = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.username.ilike(needle), User.email.ilike(needle)))
    now = datetime.now(timezone.utc)
    if status == "active":
        stmt = stmt.where(UserSubscription.status == "active",
                          or_(UserSubscription.expires_at.is_(None), UserSubscription.expires_at > now))
    elif status == "expired":
        stmt = stmt.where(or_(UserSubscription.status == "expired",
                              (UserSubscription.status == "active") & (UserSubscription.expires_at <= now)))
    elif status == "cancelled":
        stmt = stmt.where(UserSubscription.status == "cancelled")
    stmt = stmt.order_by(UserSubscription.created_at.desc()).limit(200)
    rows = (await db.execute(stmt)).all()
    return {"members": [{"subscription_id": str(sub.id), "user_id": str(user.id),
                          "username": user.username, "email": user.email,
                          "plan": plan.code, "plan_name": plan.name,
                          "status": ("expired" if sub.expires_at and sub.expires_at <= now and sub.status == "active" else sub.status),
                          "starts_at": sub.starts_at.isoformat(),
                          "expires_at": sub.expires_at.isoformat() if sub.expires_at else None}
                         for sub, user, plan in rows]}


@router.get("/users")
async def search_users(response: Response, q: str = Query(min_length=2, max_length=128),
                       db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    needle = f"%{q.strip()}%"
    users = (await db.scalars(select(User).where(
        or_(User.username.ilike(needle), User.email.ilike(needle))
    ).order_by(User.username).limit(50))).all()
    return {"users": [{"id": str(user.id), "username": user.username, "email": user.email}
                       for user in users]}


@router.post("/members", status_code=201)
async def assign_subscription(payload: AssignSubscription, response: Response,
                              actor: User = Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db),
                              redis_conn: aioredis.Redis = Depends(get_redis)):
    response.headers["Cache-Control"] = "no-store"
    user = await db.scalar(select(User).where(User.id == payload.user_id).with_for_update())
    plan = await db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == payload.plan_code.upper(), SubscriptionPlan.is_active.is_(True)))
    if not user or not plan:
        raise HTTPException(404, "User or active plan not found")
    now = datetime.now(timezone.utc)
    starts = payload.starts_at or now
    expires = payload.expires_at
    if starts.tzinfo is None:
        starts = starts.replace(tzinfo=timezone.utc)
    if expires is not None and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if starts > now:
        raise HTTPException(422, "Future-dated assignments are not supported")
    if expires and expires <= starts:
        raise HTTPException(422, "Expiration must follow the start date")
    if expires is None and plan.duration_days:
        expires = starts + timedelta(days=plan.duration_days)
    current = (await db.scalars(select(UserSubscription).where(
        UserSubscription.user_id == user.id, UserSubscription.status == "active"
    ))).all()
    replaced_ids = [str(old.id) for old in current]
    for old in current:
        old.status = "cancelled"
        old.cancelled_at = now
    sub = UserSubscription(user_id=user.id, plan_id=plan.id, status="active", starts_at=starts,
                           expires_at=expires, assigned_by=actor.id, note=payload.note)
    db.add(sub)
    db.add(AuditLog(user_id=actor.id, action="subscription.assigned", target_entity="user_subscription",
                    target_id=str(sub.id), metadata_json={"user_id": str(user.id), "plan": plan.code,
                                                         "expires_at": expires.isoformat() if expires else None,
                                                         "replaced_subscriptions": replaced_ids}))
    await db.commit()
    await invalidate_playback_authz_user(redis_conn, str(user.id))
    return {"subscription_id": str(sub.id), "plan": plan.code, "expires_at": expires.isoformat() if expires else None}


@router.post("/members/{subscription_id}/extend")
async def extend_subscription(subscription_id: uuid.UUID, payload: ExtendSubscription,
                              actor: User = Depends(require_owner_or_admin), db: AsyncSession = Depends(get_db),
                              redis_conn: aioredis.Redis = Depends(get_redis)):
    owner_id = await db.scalar(select(UserSubscription.user_id).where(
        UserSubscription.id == subscription_id
    ))
    if owner_id is None:
        raise HTTPException(404, "Active subscription not found")
    await db.scalar(select(User).where(User.id == owner_id).with_for_update())
    sub = await db.scalar(select(UserSubscription).where(
        UserSubscription.id == subscription_id
    ).with_for_update())
    if not sub or sub.status != "active":
        raise HTTPException(404, "Active subscription not found")
    now = datetime.now(timezone.utc)
    base = max(sub.expires_at, now) if sub.expires_at else now
    sub.expires_at = base + timedelta(days=payload.days)
    db.add(AuditLog(user_id=actor.id, action="subscription.extended", target_entity="user_subscription",
                    target_id=str(sub.id), metadata_json={"days": payload.days, "expires_at": sub.expires_at.isoformat()}))
    await db.commit()
    await invalidate_playback_authz_user(redis_conn, str(sub.user_id))
    return {"subscription_id": str(sub.id), "expires_at": sub.expires_at.isoformat()}


@router.post("/members/{subscription_id}/cancel")
async def cancel_subscription(subscription_id: uuid.UUID, actor: User = Depends(require_owner_or_admin),
                              db: AsyncSession = Depends(get_db),
                              redis_conn: aioredis.Redis = Depends(get_redis)):
    owner_id = await db.scalar(select(UserSubscription.user_id).where(
        UserSubscription.id == subscription_id
    ))
    if owner_id is None:
        raise HTTPException(404, "Active subscription not found")
    await db.scalar(select(User).where(User.id == owner_id).with_for_update())
    sub = await db.scalar(select(UserSubscription).where(
        UserSubscription.id == subscription_id
    ).with_for_update())
    if not sub or sub.status != "active":
        raise HTTPException(404, "Active subscription not found")
    sub.status = "cancelled"
    sub.cancelled_at = datetime.now(timezone.utc)
    db.add(AuditLog(user_id=actor.id, action="subscription.cancelled", target_entity="user_subscription", target_id=str(sub.id)))
    await db.commit()
    await invalidate_playback_authz_user(redis_conn, str(sub.user_id))
    return {"subscription_id": str(sub.id), "status": sub.status}


@router.get("/sessions")
async def list_playback_sessions(response: Response, redis_conn: aioredis.Redis = Depends(get_redis)):
    """List live Redis playback sessions without exposing cookies or JWTs."""
    response.headers["Cache-Control"] = "no-store"
    sessions = []
    async for key in redis_conn.scan_iter(match="pb:user-sessions:*"):
        user_id = key.rsplit(":", 1)[-1]
        ids = await redis_conn.zrange(key, 0, -1)
        for sid in ids:
            sid = sid.decode() if isinstance(sid, bytes) else str(sid)
            data = await redis_conn.hgetall(_skey(sid))
            if not data:
                await redis_conn.zrem(key, sid)
                continue
            sessions.append({"session_id": sid, "user_id": data.get("user_id") or user_id,
                             "video_id": data.get("video_id"), "plan": data.get("plan", ""),
                             "created_at": data.get("created_at"), "last_seen_at": data.get("last_seen_at"),
                             "expires_at": data.get("expires_at"), "revoked": data.get("revoked") == "1"})
    sessions.sort(key=lambda x: int(x.get("last_seen_at") or 0), reverse=True)
    return {"sessions": sessions[:500], "total": len(sessions)}


@router.delete("/sessions/{session_id}")
async def end_playback_session(session_id: str, actor: User = Depends(require_owner_or_admin),
                              redis_conn: aioredis.Redis = Depends(get_redis),
                              db: AsyncSession = Depends(get_db)):
    data = await redis_conn.hgetall(_skey(session_id))
    if not data:
        raise HTTPException(404, "Active playback session not found")
    db.add(AuditLog(user_id=actor.id, action="playback.session.ended", target_entity="playback_session",
                    target_id=session_id, metadata_json={"user_id": data.get("user_id"), "video_id": data.get("video_id")}))
    await db.commit()
    # Persist revocation first. If Redis later restores an older RDB snapshot,
    # playback_session verifies this durable record before allowing any media.
    await revoke_playback_session(redis_conn, session_id)
    return {"session_id": session_id, "ended": True}
