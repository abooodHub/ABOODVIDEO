"""Small local entitlement policy derived from the existing account model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from enum import StrEnum

from app.core.config import settings
from app.models.user import User, UserRole
from app.security.playback_session import quality_rank
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.subscription import SubscriptionPlan, UserSubscription


@dataclass(frozen=True)
class PlaybackEntitlement:
    plan: str
    max_quality: str
    download_allowed: bool
    restricted_content: bool
    allowed_qualities: tuple[str, ...] = ()
    allow_hdr: bool = False
    allow_dolby_vision: bool = False
    max_concurrent_streams: int = 1
    policy_version: int = 1
    allowed_codecs: tuple[str, ...] = ("h264", "h265")
    expires_at: Optional[datetime] = None


class Entitlement(StrEnum):
    """Stable capability keys exposed to application services, never the UI."""

    PLAYBACK = "playback.watch"
    DOWNLOAD = "media.download"
    RESTRICTED_CONTENT = "content.restricted"


def _bounded_quality(requested: str, fallback: str) -> str:
    requested_rank = quality_rank(requested) or 0
    if requested_rank and requested_rank <= 2160:
        return requested
    return fallback


def playback_entitlement_for_user(user: Optional[User]) -> PlaybackEntitlement:
    """Resolve current user plan and caps; unknown/inactive identities fail closed."""
    if user is None or not user.is_active or user.role == UserRole.BANNED:
        return PlaybackEntitlement("FREE", settings.FREE_MAX_QUALITY, False, False,
                                   _default_qualities(settings.FREE_MAX_QUALITY), False, False,
                                   settings.PLAYBACK_MAX_CONCURRENT_SESSIONS)
    if user.role in (UserRole.OWNER, UserRole.ADMIN):
        return PlaybackEntitlement("PLATFORM_ADMIN", "2160p", True, True,
                                   tuple(["360p", "480p", "720p", "1080p", "1440p", "2160p"]), True, True,
                                   settings.PLAYBACK_MAX_CONCURRENT_SESSIONS)

    now = datetime.now(timezone.utc)
    vip_until_active = user.vip_until is not None and (
        user.vip_until if user.vip_until.tzinfo else user.vip_until.replace(tzinfo=timezone.utc)
    ) > now
    vip_active = (user.role == UserRole.VIP and (user.vip_until is None or vip_until_active)) or vip_until_active
    if vip_active:
        return PlaybackEntitlement(
            "VIP",
            _bounded_quality(settings.VIP_MAX_QUALITY, "720p"),
            False,
            True,
            _default_qualities(settings.VIP_MAX_QUALITY), True, True,
            settings.PLAYBACK_MAX_CONCURRENT_SESSIONS,
            expires_at=(user.vip_until if user.vip_until and user.vip_until.tzinfo
                        else user.vip_until.replace(tzinfo=timezone.utc) if user.vip_until else None),
        )
    return PlaybackEntitlement("FREE", settings.FREE_MAX_QUALITY, False, False,
                               _default_qualities(settings.FREE_MAX_QUALITY), False, False,
                               settings.PLAYBACK_MAX_CONCURRENT_SESSIONS)


def _default_qualities(max_quality: str) -> tuple[str, ...]:
    cap = quality_rank(max_quality) or 720
    return tuple(q for q in ("360p", "480p", "720p", "1080p", "1440p", "2160p")
                 if (quality_rank(q) or 0) <= cap)


async def playback_entitlement_for_user_db(
    db: AsyncSession, user: Optional[User],
) -> PlaybackEntitlement:
    """Resolve the latest explicit assignment; expired/cancelled plans fall to FREE.

    Accounts with no subscription history retain legacy VIP/vip_until behavior.
    Once an explicit record exists, it takes precedence and its expiration cannot
    be bypassed by a legacy VIP role.
    """
    legacy = playback_entitlement_for_user(user)
    if user is None or not user.is_active or user.role == UserRole.BANNED:
        free_plan = await db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "FREE").with_for_update(read=True))
        return _resolve_subscription_rows(user, None, None, free_plan, legacy)
    if user.role in (UserRole.OWNER, UserRole.ADMIN):
        return legacy
    # Shared locks keep subscription and plan edits from committing between
    # this database decision and the end of the playback request transaction.
    # A platform-local subscription is an independent override: any local row,
    # including a cancellation/expiry, takes precedence over the WordPress
    # projection. If there is no local history, the latest synced WP row is used.
    result = await db.execute(
        select(UserSubscription, SubscriptionPlan)
        .join(SubscriptionPlan, SubscriptionPlan.id == UserSubscription.plan_id)
        .where(UserSubscription.user_id == user.id, UserSubscription.source.in_(("local", "wordpress")))
        .order_by(
            case((UserSubscription.source == "local", 0), else_=1),
            UserSubscription.created_at.desc(), UserSubscription.id.desc(),
        )
        .limit(1)
        .with_for_update(read=True, of=(UserSubscription, SubscriptionPlan))
    )
    record = result.first()
    row, plan = record if record else (None, None)
    free_plan = None
    if row is None or row.status != "active" or (row.starts_at and row.starts_at > datetime.now(timezone.utc)) or (
        row.expires_at is not None and row.expires_at <= datetime.now(timezone.utc)
    ) or not plan.is_active:
        free_plan = await db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "FREE").with_for_update(read=True))
    return _resolve_subscription_rows(user, row, plan, free_plan, legacy)


def _resolve_subscription_rows(user, row, plan, free_plan, legacy: PlaybackEntitlement) -> PlaybackEntitlement:
    """Resolve preloaded subscription rows without any further database access."""
    if user is None or not user.is_active or user.role == UserRole.BANNED:
        return _plan_entitlement(free_plan) if free_plan and free_plan.is_active else legacy
    if row is None:
        if legacy.plan != "FREE":
            return legacy
        return _plan_entitlement(free_plan) if free_plan and free_plan.is_active else legacy
    now = datetime.now(timezone.utc)
    if row.status != "active" or (row.starts_at and row.starts_at > now) or (
        row.expires_at is not None and row.expires_at <= now
    ) or not plan or not plan.is_active:
        return _plan_entitlement(free_plan) if free_plan and free_plan.is_active else _free_entitlement()
    return _plan_entitlement(plan, row.expires_at)


def _plan_entitlement(plan: SubscriptionPlan, expires_at: Optional[datetime] = None) -> PlaybackEntitlement:
    qualities = tuple(q for q in (plan.allowed_qualities or []) if quality_rank(q))
    max_quality = max(qualities, key=lambda q: quality_rank(q) or 0, default="360p")
    return PlaybackEntitlement(
        plan.code, max_quality, False, plan.code.upper() != "FREE", qualities,
        bool(plan.allow_hdr), bool(plan.allow_dolby_vision),
        max(1, int(plan.max_concurrent_streams)), int(plan.policy_version or 1),
        tuple(codec for codec in getattr(plan, "allowed_codecs", ["h264", "h265"])
              if codec in {"h264", "h265"}),
        expires_at,
    )


def _free_entitlement() -> PlaybackEntitlement:
    return PlaybackEntitlement("FREE", settings.FREE_MAX_QUALITY, False, False,
                               _default_qualities(settings.FREE_MAX_QUALITY), False, False,
                               settings.PLAYBACK_MAX_CONCURRENT_SESSIONS)


def has_entitlement(user: Optional[User], capability: Entitlement | str) -> bool:
    """Fail-closed general capability check over the canonical plan projection."""
    try:
        required = Entitlement(capability)
    except (ValueError, TypeError):
        return False
    if user is None or not user.is_active or user.role == UserRole.BANNED:
        return False
    current = playback_entitlement_for_user(user)
    return {
        Entitlement.PLAYBACK: True,
        Entitlement.DOWNLOAD: current.download_allowed,
        Entitlement.RESTRICTED_CONTENT: current.restricted_content,
    }[required]
