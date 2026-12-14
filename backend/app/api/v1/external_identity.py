"""Optional trusted external identity assertion verification endpoint."""

import hashlib
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.models.audit import AuditLog
from app.models.subscription import ExternalIdentityLink, SubscriptionPlan, UserSubscription
from app.models.user import User, UserRole
from app.security.external_identity import (
    ExternalIdentityError,
    verify_external_identity,
    verify_external_membership_event,
)
from app.security.hashing import hash_password


router = APIRouter(prefix="/identity/external", tags=["External Identity"])


class ExternalAssertion(BaseModel):
    assertion: str = Field(min_length=1, max_length=8192)


class VerifiedExternalIdentity(BaseModel):
    external_user_id: str
    display_name: str
    plan: str
    entitlements: dict[str, Any]
    issued_at: int
    expires_at: int


class ExternalMembershipEvent(BaseModel):
    assertion: str = Field(min_length=1, max_length=8192)


class ExternalMembershipResult(BaseModel):
    user_id: str
    plan: str
    event_sequence: int
    applied: bool


@router.post("/verify", response_model=VerifiedExternalIdentity)
async def verify_external_assertion(
    payload: ExternalAssertion,
    replay_store=Depends(get_redis),
):
    if not settings.EXTERNAL_IDENTITY_SECRET or not settings.EXTERNAL_IDENTITY_ISSUER or not settings.EXTERNAL_IDENTITY_AUDIENCE:
        raise HTTPException(status_code=503, detail="External identity integration is not configured")
    try:
        return await verify_external_identity(
            payload.assertion,
            secret=settings.EXTERNAL_IDENTITY_SECRET,
            issuer=settings.EXTERNAL_IDENTITY_ISSUER,
            audience=settings.EXTERNAL_IDENTITY_AUDIENCE,
            replay_store=replay_store,
        )
    except ExternalIdentityError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="External identity assertion rejected",
        ) from exc


@router.post("/sync", response_model=ExternalMembershipResult)
async def sync_external_membership(
    payload: ExternalMembershipEvent,
    db: AsyncSession = Depends(get_db),
):
    """Apply a signed WordPress membership snapshot in monotonic PG order."""
    if not settings.EXTERNAL_IDENTITY_SECRET or not settings.EXTERNAL_IDENTITY_ISSUER or not settings.EXTERNAL_IDENTITY_AUDIENCE:
        raise HTTPException(status_code=503, detail="External membership integration is not configured")
    try:
        event = verify_external_membership_event(
            payload.assertion,
            secret=settings.EXTERNAL_IDENTITY_SECRET,
            issuer=settings.EXTERNAL_IDENTITY_ISSUER,
            audience=settings.EXTERNAL_IDENTITY_AUDIENCE,
        )
    except ExternalIdentityError as exc:
        raise HTTPException(status_code=401, detail="External membership assertion rejected") from exc

    try:
        link = await db.scalar(
            select(ExternalIdentityLink)
            .where(
                ExternalIdentityLink.provider == event["provider"],
                ExternalIdentityLink.external_subject == event["external_subject"],
            )
            .with_for_update()
        )
        if link and event["event_sequence"] <= link.last_event_sequence:
            exact_retry = (
                event["event_sequence"] == link.last_event_sequence
                and event["event_id"] == link.last_event_id
            )
            if not exact_retry:
                raise HTTPException(status_code=409, detail="Stale external membership event")
            plan = await db.scalar(
                select(SubscriptionPlan.code)
                .join(UserSubscription, UserSubscription.plan_id == SubscriptionPlan.id)
                .where(UserSubscription.user_id == link.user_id, UserSubscription.source == "wordpress")
                .order_by(UserSubscription.updated_at.desc(), UserSubscription.id.desc())
                .limit(1)
            )
            return ExternalMembershipResult(
                user_id=str(link.user_id), plan=plan or "FREE",
                event_sequence=event["event_sequence"], applied=False,
            )

        if link is None:
            digest = hashlib.sha256(f'{event["provider"]}\0{event["external_subject"]}'.encode()).hexdigest()
            user = User(
                id=uuid.uuid4(),
                email=f"wp-{digest[:40]}@external.invalid",
                username=f"wp_{digest[:48]}",
                hashed_password=hash_password(secrets.token_urlsafe(48)),
                role=UserRole.USER,
                is_active=True,
            )
            db.add(user)
            await db.flush()
            link = ExternalIdentityLink(
                provider=event["provider"], external_subject=event["external_subject"],
                user_id=user.id,
            )
            db.add(link)
            await db.flush()

        # Playback entitlement reads hold a shared lock on the platform user.
        # Take the matching exclusive lock before changing the projection so a
        # HLS authorization cannot race a committed WordPress downgrade.
        await db.scalar(select(User).where(User.id == link.user_id).with_for_update())

        effective_plan = event["plan"]
        expiry_epoch = event["membership_expires_at"]
        membership_expiry = datetime.fromtimestamp(expiry_epoch, tz=timezone.utc) if expiry_epoch else None
        if effective_plan == "VIP" and membership_expiry is not None and membership_expiry <= datetime.now(timezone.utc):
            effective_plan = "FREE"
            membership_expiry = None
        plan = await db.scalar(
            select(SubscriptionPlan).where(
                SubscriptionPlan.code == effective_plan,
                SubscriptionPlan.is_active.is_(True),
            ).with_for_update(read=True)
        )
        if not plan:
            raise HTTPException(status_code=503, detail="Mapped subscription plan is unavailable")

        subscription = await db.scalar(
            select(UserSubscription)
            .where(
                UserSubscription.user_id == link.user_id,
                UserSubscription.source == "wordpress",
                UserSubscription.external_subject == event["external_subject"],
            )
            .with_for_update()
        )
        now = datetime.now(timezone.utc)
        if subscription is None:
            subscription = UserSubscription(
                user_id=link.user_id, source="wordpress",
                external_subject=event["external_subject"], starts_at=now,
            )
            db.add(subscription)
        subscription.plan_id = plan.id
        subscription.status = "active"
        subscription.starts_at = now
        subscription.expires_at = membership_expiry
        subscription.cancelled_at = None
        link.last_event_sequence = event["event_sequence"]
        link.last_event_id = event["event_id"]
        db.add(AuditLog(
            user_id=link.user_id,
            action="subscription.external_sync",
            target_entity="external_identity",
            target_id=str(link.id),
            metadata_json={
                "provider": event["provider"],
                "plan": effective_plan,
                "event_sequence": event["event_sequence"],
                "membership_expires_at": membership_expiry.isoformat() if membership_expiry else None,
            },
        ))
        await db.commit()
        return ExternalMembershipResult(
            user_id=str(link.user_id), plan=effective_plan,
            event_sequence=event["event_sequence"], applied=True,
        )
    except HTTPException:
        await db.rollback()
        raise
    except IntegrityError as exc:
        await db.rollback()
        # A concurrent first event may create the provider mapping. The caller
        # can retry the same signed event; all committed writes are idempotent.
        raise HTTPException(status_code=409, detail="Concurrent external membership update; retry") from exc
