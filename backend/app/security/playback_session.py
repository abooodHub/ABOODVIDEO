"""Secure short-lived Playback Sessions authorized through an HttpOnly cookie.

Architecture (Phase 1 - VIP ready):

- A *principal* represents the watching identity for one browser (owner, admin,
  VIP subscriber, or anonymous viewer). It is created when an authorized watch
  page is rendered and is carried in the ``abood_playback`` HttpOnly cookie
  (opaque random secret, never exposed to JavaScript).
- A *session* binds a principal to one video and lives in Redis with a 15 minute
  sliding TTL. Subscription and quality permissions are resolved from PostgreSQL
  for each media request and are never stored as session authority.
- Every playback resource (master playlist, variants, segments, subtitles,
  fonts, poster, encryption key) is authorized per request:
  the session id in the URL plus the cookie secret are BOTH required, so a
  copied URL without the authorized browser session fails with 401/403.

Future ABOODVIDEO VIP fields (external_user_id, plan, max_quality,
download_allowed, concurrent_stream_limit) are already part of the principal
record; only the WordPress-side issuer remains to be integrated.
"""
import hashlib
import json
import re
import secrets
import time


async def ok_embed_policy(db, subject, fallback):
    from fastapi import HTTPException
    from app.services.entitlements import PlaybackEntitlement
    try:
        _, expiry, cap = subject.rsplit(":", 2)
        if int(expiry) <= time.time() or cap not in {"360p","480p","720p","1080p","1440p","2160p"}:
            raise ValueError()
    except (ValueError, AttributeError):
        raise HTTPException(403, "انتهت صلاحية المشاهدة")
    levels = tuple(q for q in ("360p", "480p", "720p", "1080p", "1440p", "2160p")
                   if quality_rank(q) <= quality_rank(cap))
    return PlaybackEntitlement(
        plan="VIP" if cap == "2160p" else "FREE",
        max_quality=cap, download_allowed=False, restricted_content=False,
        allowed_qualities=levels, max_concurrent_streams=1,
    )


import uuid
from typing import Any, Dict, Optional, Tuple

import redis.asyncio as aioredis
from sqlalchemy import case, exists, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.config import settings
from app.core.logging import get_logger
from app.models.video import Video, VideoRendition, VideoSubtitle, VideoStatus, VideoVisibility
from app.models.user import User, UserRole
from app.models.audit import AuditLog
from app.models.setting import SystemSetting
from app.models.subscription import SubscriptionPlan, UserSubscription

logger = get_logger("playback_session")

QUALITY_RANK = {
    "360p": 360,
    "480p": 480,
    "720p": 720,
    "1080p": 1080,
    "1440p": 1440,
    "2160p": 2160,
    "4K": 2160,
}

_QUALITY_LABEL_RE = re.compile(r"^(\d{3,4})p?(?:-(?:h264|h265))?$", re.IGNORECASE)


def quality_rank(label: Optional[str]) -> Optional[int]:
    """Map a quality label ('2160p', '4K') to its numeric rank (height)."""
    if not label:
        return None
    label = label.strip()
    if label in QUALITY_RANK:
        return QUALITY_RANK[label]
    m = _QUALITY_LABEL_RE.match(label)
    if m:
        return int(m.group(1))
    return None


def highest_rendition_rank(renditions) -> int:
    """Best available quality rank from a video's rendition list."""
    best = 0
    for r in renditions or []:
        rank = quality_rank(getattr(r, "quality_label", None))
        if rank is None:
            h = getattr(r, "resolution_height", None)
            rank = int(h) if h else None
        if rank and rank > best:
            best = rank
    return best


def _hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _pkey(principal_hash: str) -> str:
    return f"pb:principal:{principal_hash}"


def _skey(session_id: str) -> str:
    return f"pb:sess:{session_id}"


def _plist_key(principal_hash: str) -> str:
    return f"pb:plist:{principal_hash}"


def _user_sessions_key(user_id: str) -> str:
    return f"pb:user-sessions:{user_id or 'anonymous'}"


def _video_sessions_key(video_id: str) -> str:
    return f"pb:video-sessions:{video_id}"


def _authz_snapshot_key(session_id: str) -> str:
    return f"pb:authz-snapshot:{session_id}"


async def invalidate_playback_authz_session(redis_conn: aioredis.Redis, session_id: str) -> None:
    await redis_conn.delete(_authz_snapshot_key(session_id))


async def invalidate_playback_authz_user(redis_conn: aioredis.Redis, user_id: str) -> int:
    ids = await redis_conn.zrange(_user_sessions_key(str(user_id)), 0, -1)
    if not ids:
        return 0
    pipe = redis_conn.pipeline(transaction=False)
    for sid in ids:
        pipe.delete(_authz_snapshot_key(sid))
    await pipe.execute()
    return len(ids)


async def invalidate_playback_authz_video(redis_conn: aioredis.Redis, video_id: str) -> int:
    ids = await redis_conn.zrange(_video_sessions_key(str(video_id)), 0, -1)
    if not ids:
        return 0
    pipe = redis_conn.pipeline(transaction=False)
    for sid in ids:
        pipe.delete(_authz_snapshot_key(sid))
    await pipe.execute()
    return len(ids)


async def invalidate_all_playback_authz(redis_conn: aioredis.Redis) -> int:
    keys = [key async for key in redis_conn.scan_iter(match="pb:authz-snapshot:*")]
    if keys:
        await redis_conn.delete(*keys)
    return len(keys)


def invalidate_playback_authz_video_sync(redis_conn, video_id: str) -> int:
    ids = redis_conn.zrange(_video_sessions_key(str(video_id)), 0, -1)
    if not ids:
        return 0
    keys = [_authz_snapshot_key(sid) for sid in ids]
    return int(redis_conn.delete(*keys)) if keys else 0


def mask_session_for_logs(session_id: Optional[str]) -> str:
    """Short non-reversible identifier for logs."""
    if not session_id or len(session_id) < 8:
        return "[none]"
    return f"{session_id[:6]}...{session_id[-4:]}"


async def create_playback_principal(
    redis_conn: aioredis.Redis,
    *,
    user_id: Optional[str],
    external_user_id: Optional[str],
    plan: str,  # "owner" | "admin" | "vip" | "free"
    max_quality: str,
    download_allowed: bool,
    concurrent_stream_limit: int,
    allowed_qualities: Optional[list[str]] = None,
    allowed_codecs: Optional[list[str]] = None,
    allow_hdr: bool = False,
    allow_dolby_vision: bool = False,
    policy_version: int = 1,
    user_agent: str = "",
    ip: str = "",
    ttl_seconds: Optional[int] = None,
) -> str:
    """Create a playback principal and return its opaque secret (cookie value)."""
    ttl = ttl_seconds or settings.PLAYBACK_SESSION_TTL_SECONDS
    secret = secrets.token_urlsafe(32)
    ph = _hash_secret(secret)
    now = int(time.time())

    ua_hash = hashlib.sha256(f"{user_agent[:128]}:{settings.SECRET_KEY}".encode()).hexdigest()[:32]
    ip_hash = hashlib.sha256(f"{ip}:{settings.SECRET_KEY}".encode()).hexdigest()[:32]

    record = {
        "user_id": user_id or "",
        "external_user_id": external_user_id or "",
        "concurrent_stream_limit": str(concurrent_stream_limit),
        "created_at": str(now),
        "expires_at": str(now + ttl),
        "last_seen_at": str(now),
        "revoked": "0",
        "ua_hash": ua_hash,
        "ip_hash": ip_hash,
    }
    await redis_conn.hset(_pkey(ph), mapping=record)
    await redis_conn.expire(_pkey(ph), ttl)
    return secret


async def create_playback_session(
    redis_conn: aioredis.Redis,
    *,
    principal_secret: str,
    video_id,
    generation_id,
    authorization_type: str,  # "admin" | "share" | "public" | "drive_share" | "wordpress"
    share_id: Optional[str] = None,
    viewer_session_id: Optional[str] = None,
    max_quality: str,
    allowed_qualities: Optional[list[str]] = None,
    allowed_codecs: Optional[list[str]] = None,
    allow_hdr: bool = False,
    allow_dolby_vision: bool = False,
    policy_version: int = 1,
    download_allowed: bool,
    ttl_seconds: Optional[int] = None,
    drive_share_token: Optional[str] = None,
    drive_share_password_version: Optional[str] = None,
    external_identity_provider: Optional[str] = None,
    external_identity_subject: Optional[str] = None,
) -> str:
    """Create a playback session bound to the principal's video. Returns session id."""
    ttl = ttl_seconds or settings.PLAYBACK_SESSION_TTL_SECONDS
    ph = _hash_secret(principal_secret)
    sid = secrets.token_urlsafe(18)
    now = int(time.time())
    owner_id = await redis_conn.hget(_pkey(ph), "user_id") or "anonymous"
    record = {
        "principal_hash": ph,
        "user_id": owner_id,
        "video_id": str(video_id),
        "generation_id": str(generation_id),
        "authorization_type": authorization_type,
        "drive_share_token": drive_share_token or "",
        "drive_share_password_version": drive_share_password_version or "",
        "external_identity_provider": external_identity_provider or "",
        "external_identity_subject": external_identity_subject or "",
        "share_id": share_id or "",
        "viewer_session_id": viewer_session_id or "",
        "signed_capability": "1",
        "created_at": str(now),
        "expires_at": str(now + ttl),
        "last_seen_at": str(now),
        "revoked": "0",
    }
    # Register and enforce the cap atomically across API processes.
    plist = _plist_key(ph)
    limit = settings.PLAYBACK_MAX_CONCURRENT_SESSIONS
    await redis_conn.eval("""
        redis.call('HSET', KEYS[1], unpack(ARGV, 5))
        redis.call('EXPIRE', KEYS[1], ARGV[2])
        for _, old in ipairs(redis.call('ZRANGE', KEYS[2], 0, -1)) do
            if redis.call('EXISTS', 'pb:sess:' .. old) == 0 then
                redis.call('ZREM', KEYS[2], old)
            end
        end
        redis.call('ZADD', KEYS[2], ARGV[4], ARGV[1])
        local personal_limit = tonumber(redis.call('HGET', KEYS[3], 'concurrent_stream_limit')) or tonumber(ARGV[3])
        local cap = math.max(1, math.min(tonumber(ARGV[3]), personal_limit))
        local excess = redis.call('ZCARD', KEYS[2]) - cap
        if excess > 0 then
            for _, old in ipairs(redis.call('ZRANGE', KEYS[2], 0, excess - 1)) do
                local oldkey = 'pb:sess:' .. old
                local olduser = redis.call('HGET', oldkey, 'user_id')
                local oldvideo = redis.call('HGET', oldkey, 'video_id')
                if olduser then redis.call('ZREM', 'pb:user-sessions:' .. olduser, old) end
                if oldvideo then redis.call('ZREM', 'pb:video-sessions:' .. oldvideo, old) end
                redis.call('DEL', oldkey)
                redis.call('ZREM', KEYS[2], old)
            end
        end
        redis.call('EXPIRE', KEYS[2], ARGV[2])
        local user = redis.call('HGET', KEYS[1], 'user_id') or 'anonymous'
        local video = redis.call('HGET', KEYS[1], 'video_id')
        local userkey = 'pb:user-sessions:' .. user
        redis.call('ZADD', userkey, ARGV[4], ARGV[1])
        if video then redis.call('ZADD', 'pb:video-sessions:' .. video, ARGV[4], ARGV[1]) end
        local user_excess = redis.call('ZCARD', userkey) - cap
        if user_excess > 0 then
            for _, old in ipairs(redis.call('ZRANGE', userkey, 0, user_excess - 1)) do
                local oldkey = 'pb:sess:' .. old
                local oldph = redis.call('HGET', oldkey, 'principal_hash')
                local oldvideo = redis.call('HGET', oldkey, 'video_id')
                if oldph then redis.call('ZREM', 'pb:plist:' .. oldph, old) end
                if oldvideo then redis.call('ZREM', 'pb:video-sessions:' .. oldvideo, old) end
                redis.call('DEL', oldkey)
                redis.call('ZREM', userkey, old)
            end
        end
        redis.call('EXPIRE', userkey, ARGV[2])
        if video then redis.call('EXPIRE', 'pb:video-sessions:' .. video, ARGV[2]) end
        return 1
    """, 3, _skey(sid), plist, _pkey(ph), sid, ttl, limit, time.time(),
        *[item for pair in record.items() for item in pair])
    return sid


async def revoke_playback_session(redis_conn: aioredis.Redis, session_id: str) -> None:
    """Revoke a single playback session immediately."""
    record = await redis_conn.hgetall(_skey(session_id))
    if record:
        secret = await redis_conn.hget(_pkey(record.get("principal_hash", "")), "user_id")
        pipe = redis_conn.pipeline(transaction=False)
        pipe.zrem(_plist_key(record.get("principal_hash", "")), session_id)
        pipe.zrem(_user_sessions_key(secret or "anonymous"), session_id)
        pipe.zrem(_video_sessions_key(record.get("video_id", "")), session_id)
        await pipe.execute()
    await redis_conn.delete(_skey(session_id))
    await invalidate_playback_authz_session(redis_conn, session_id)


async def revoke_playback_principal(redis_conn: aioredis.Redis, principal_secret: str) -> None:
    """Revoke a principal and every playback session derived from it."""
    ph = _hash_secret(principal_secret)
    plist = _plist_key(ph)
    sids = await redis_conn.zrange(plist, 0, -1)
    if sids:
        for sid in sids:
            await redis_conn.delete(_skey(sid), _authz_snapshot_key(sid))
        await redis_conn.delete(plist)
    await redis_conn.delete(_pkey(ph))


async def _sliding_refresh(redis_conn: aioredis.Redis, sid: str, ph: str, ttl: int,
                           session: Dict[str, str]) -> None:
    """Extend session and principal lifetime (15 minute sliding expiry)."""
    now = int(time.time())
    pipe = redis_conn.pipeline(transaction=False)
    pipe.hset(_skey(sid), mapping={"last_seen_at": str(now), "expires_at": str(now + ttl)})
    pipe.expire(_skey(sid), ttl)
    pipe.hset(_pkey(ph), mapping={"last_seen_at": str(now), "expires_at": str(now + ttl)})
    pipe.expire(_pkey(ph), ttl)
    pipe.expire(_plist_key(ph), ttl)
    if session:
        user_key = _user_sessions_key(session.get("user_id", "anonymous"))
        pipe.zadd(user_key, {sid: now})
        pipe.expire(user_key, ttl)
        if session.get("video_id"):
            video_key = _video_sessions_key(session["video_id"])
            pipe.zadd(video_key, {sid: now})
            pipe.expire(video_key, ttl)
    await pipe.execute()


async def verify_playback_session(
    db: AsyncSession,
    redis_conn: aioredis.Redis,
    session_id: str,
    principal_secret: str,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Authorize a playback request.

    Returns (context, None) on success where context contains "video",
    "session" and "principal"; returns (None, reason) on failure.
    """
    if not session_id or not principal_secret:
        return None, "missing_credentials"

    read_pipe = redis_conn.pipeline(transaction=False)
    read_pipe.hgetall(_skey(session_id))
    read_pipe.hgetall(_pkey(_hash_secret(principal_secret)))
    s, p = await read_pipe.execute()
    if not s:
        return None, "session_not_found"
    requires_signed_capability = (
        s.get("signed_capability") == "1" or "allowed_qualities" in s
    )
    if s.get("revoked") == "1":
        return None, "session_revoked"

    now = int(time.time())
    if now > int(s.get("expires_at", "0")):
        return None, "session_expired"

    ph = _hash_secret(principal_secret)
    if s.get("principal_hash") != ph:
        return None, "principal_mismatch"

    if not p:
        return None, "principal_not_found"
    if p.get("revoked") == "1":
        return None, "principal_revoked"
    if now > int(p.get("expires_at", "0")):
        return None, "principal_expired"

    # Redis snapshots may be restored from before a cancellation. Redis proves
    # only that a short-lived session exists; the account, subscription, video,
    # rendition, and policy decisions below are read live from PostgreSQL.
    principal_user = None
    principal_user_id = p.get("user_id")
    principal_uuid = None
    if principal_user_id:
        try:
            principal_uuid = uuid.UUID(principal_user_id)
        except (ValueError, TypeError, AttributeError):
            return None, "principal_corrupt"

    revoked_expr = exists(select(AuditLog.id).where(
        AuditLog.action == "playback.session.ended",
        AuditLog.target_entity == "playback_session",
        AuditLog.target_id == session_id,
    ))
    free_plan_cte = (
        select(SubscriptionPlan)
        .where(SubscriptionPlan.code == "FREE")
        .with_for_update(read=True, of=SubscriptionPlan)
        .cte("playback_free_plan")
    )
    free_plan_alias = aliased(SubscriptionPlan, free_plan_cte)

    if principal_uuid is not None:
        # Keep row-share locks through the complete DB decision, while fetching
        # user, newest local/WP assignment, its plan, FREE fallback and durable
        # revocation in one round trip. The dependent materialized CTEs preserve
        # lock order; no authorization decision is cached in Redis.
        user_cte = (
            select(User).where(User.id == principal_uuid)
            .with_for_update(read=True, of=User)
            .cte("playback_locked_user")
        )
        user_alias = aliased(User, user_cte)
        sub_cte = (
            select(UserSubscription)
            .join(user_cte, UserSubscription.user_id == user_cte.c.id)
            .where(UserSubscription.source.in_(("local", "wordpress")))
            .order_by(
                case((UserSubscription.source == "local", 0), else_=1),
                UserSubscription.created_at.desc(), UserSubscription.id.desc(),
            )
            .limit(1)
            .with_for_update(read=True, of=UserSubscription)
            .cte("playback_locked_subscription")
        )
        sub_alias = aliased(UserSubscription, sub_cte)
        plan_cte = (
            select(SubscriptionPlan)
            .join(sub_cte, SubscriptionPlan.id == sub_cte.c.plan_id)
            .with_for_update(read=True, of=SubscriptionPlan)
            .cte("playback_locked_plan")
        )
        plan_alias = aliased(SubscriptionPlan, plan_cte)
        auth_statement = (
            select(user_alias, sub_alias, plan_alias, free_plan_alias, revoked_expr.label("revoked"))
            .select_from(user_cte)
            .outerjoin(sub_cte, true())
            .outerjoin(plan_cte, true())
            .outerjoin(free_plan_cte, true())
        )
        auth_row = (await db.execute(auth_statement)).first()
        if auth_row is None:
            return None, "principal_revoked"
        principal_user, subscription_row, subscription_plan, free_plan, revoked = auth_row
        if revoked:
            return None, "session_revoked"
        if not principal_user.is_active or principal_user.role == UserRole.BANNED:
            return None, "principal_revoked"
        if (s.get("authorization_type") == "admin"
                and principal_user.role not in (UserRole.OWNER, UserRole.ADMIN)):
            return None, "admin_authority_revoked"
    else:
        auth_row = (await db.execute(
            select(free_plan_alias, revoked_expr.label("revoked")).select_from(free_plan_cte)
        )).first()
        if auth_row is None:
            return None, "authorization_policy_unavailable"
        free_plan, revoked = auth_row
        subscription_row = subscription_plan = None
        if revoked:
            return None, "session_revoked"

    from app.services.entitlements import (
        _free_entitlement, _resolve_subscription_rows, playback_entitlement_for_user,
    )
    if principal_user and principal_user.role in (UserRole.OWNER, UserRole.ADMIN):
        current_entitlement = playback_entitlement_for_user(principal_user)
    else:
        legacy_entitlement = playback_entitlement_for_user(principal_user)
        current_entitlement = _resolve_subscription_rows(
            principal_user, subscription_row, subscription_plan, free_plan, legacy_entitlement,
        ) if free_plan is not None else _free_entitlement()
    if s.get("external_identity_provider") == "ok-donghua:embed":
        current_entitlement = await ok_embed_policy(db, s["external_identity_subject"], current_entitlement)
    s["max_quality_rank"] = str(quality_rank(current_entitlement.max_quality) or 0)
    s["allowed_qualities"] = json.dumps(list(current_entitlement.allowed_qualities))
    s["allowed_codecs"] = json.dumps(list(current_entitlement.allowed_codecs))
    s["allow_hdr"] = "1" if current_entitlement.allow_hdr else "0"
    s["allow_dolby_vision"] = "1" if current_entitlement.allow_dolby_vision else "0"
    s["policy_version"] = str(current_entitlement.policy_version)
    s["plan"] = current_entitlement.plan.lower()
    p["plan"] = current_entitlement.plan.lower()

    ttl = settings.PLAYBACK_SESSION_TTL_SECONDS
    renew_cookie = now - int(s.get("last_seen_at", "0")) >= settings.PLAYBACK_SLIDING_REFRESH_SECONDS

    # Live database state verification (same guarantees as legacy tokens)
    try:
        video_id = uuid.UUID(s["video_id"])
        expected_gen_id = uuid.UUID(s["generation_id"])
    except (KeyError, ValueError, AttributeError):
        return None, "session_corrupt"

    # One join replaces separate Video and ready-rendition round trips while
    # keeping every authorization decision grounded in the current DB state.
    from app.models.setting import SystemSetting
    from app.services.geo_access import parse_geo_policy
    from app.api.v1.playback import _PLAYBACK_QUALITY_SETTING, _parse_viewer_quality_policy
    quality_policy_value = select(SystemSetting.value).where(
        SystemSetting.key == _PLAYBACK_QUALITY_SETTING
    ).scalar_subquery()
    geo_policy_value = select(SystemSetting.value).where(
        SystemSetting.key == "playback.geo_block_policy"
    ).scalar_subquery()
    transfer_policy_value = select(SystemSetting.value).where(
        SystemSetting.key == "transfer_policy"
    ).scalar_subquery()
    joined_rows = (await db.execute(
        select(Video, VideoRendition, quality_policy_value.label("quality_policy"),
               geo_policy_value.label("geo_policy"), transfer_policy_value.label("transfer_policy"),
               VideoSubtitle)
        .outerjoin(VideoRendition, (VideoRendition.video_id == Video.id) & VideoRendition.is_ready.is_(True))
        .outerjoin(VideoSubtitle, (VideoSubtitle.video_id == Video.id)
                   & VideoSubtitle.is_playable.is_(True)
                   & VideoSubtitle.webvtt_path.is_not(None))
        .where(Video.id == video_id)
    )).all()
    video = joined_rows[0][0] if joined_rows else None

    if not video or video.status != VideoStatus.READY or video.trashed_at is not None:
        return None, "video_unavailable"
    if not video.active_generation_id or video.active_generation_id != expected_gen_id:
        return None, "generation_mismatch"

    auth_type = s.get("authorization_type")
    if auth_type == "drive_share":
        from app.services.drive_service import DriveService
        from app.security.share_access import share_password_version
        share = await DriveService.get_share_by_token(db, s.get("drive_share_token", ""))
        if (not share or video.share_revoked
                or s.get("drive_share_password_version") != share_password_version(share)
                or not await DriveService.get_shared_video_if_available(db, share, video.id)):
            return None, "share_revoked"
        if video.visibility == VideoVisibility.PRIVATE and (
            not principal_user or principal_user.role not in (UserRole.OWNER, UserRole.ADMIN)
            or (principal_user.role != UserRole.ADMIN and video.user_id != principal_user.id)
        ):
            return None, "private_video"
        if video.visibility == VideoVisibility.PASSWORD_PROTECTED:
            from app.security.playback_token import ViewerSessionManager
            if not await ViewerSessionManager.has_password_access(redis_conn, s.get("viewer_session_id"), video.id):
                return None, "password_required"
    elif auth_type == "wordpress":
        # WordPress is an identity bridge only. The linked platform account and
        # live subscription remain authoritative for every media request.
        from app.models.subscription import ExternalIdentityLink
        provider = s.get("external_identity_provider", "")
        subject = s.get("external_identity_subject", "")
        link = await db.scalar(select(ExternalIdentityLink).where(
            ExternalIdentityLink.provider == provider,
            ExternalIdentityLink.external_subject == subject,
            ExternalIdentityLink.user_id == principal_user.id if principal_user else false(),
        )) if provider and subject and principal_user else None
        if not link or video.visibility != VideoVisibility.PRIVATE or video.share_revoked:
            return None, "external_identity_revoked"
    elif auth_type != "admin":
        if video.visibility == VideoVisibility.PRIVATE:
            return None, "private_video"
        if video.visibility in (VideoVisibility.UNLISTED, VideoVisibility.PASSWORD_PROTECTED):
            token_share_id = s.get("share_id")
            if not video.share_id or video.share_id != token_share_id or video.share_revoked:
                return None, "share_revoked"

    # Entitlement values in ``s`` are request-local only. Refresh the Redis
    # optimization from DB state, but never read it as authority on a later
    # request: an RDB restore must not revive permissions. This request-local
    # copy avoids duplicate rendition-policy queries within this same request.
    rendition_rows = [row[1] for row in joined_rows if row[1] is not None]
    quality_policy = joined_rows[0][2] if joined_rows else None
    geo_policy = joined_rows[0][3] if joined_rows else None
    from app.api.v1.admin_transfer_settings import parse_transfer_policy
    transfer_policy = parse_transfer_policy(joined_rows[0][4] if joined_rows else None)
    subtitle_rows = {str(row[5].id): row[5] for row in joined_rows if row[5] is not None}
    from app.services.series_quality import disabled_for_video
    series_disabled = await disabled_for_video(db, video)
    snapshot = {
        "verified_at": now,
        "entitlement_allowed_qualities": json.loads(s.get("allowed_qualities", "[]")),
        "entitlement_policy_version": int(s.get("policy_version") or 1),
        "global_allowed": sorted(_parse_viewer_quality_policy(quality_policy) - series_disabled),
        "geo_policy": parse_geo_policy(geo_policy),
        "transfer_policy": transfer_policy,
        "subtitles": [{
            "id": str(sub.id), "label": sub.label, "language_code": sub.language_code,
            "is_default": bool(sub.is_default), "is_forced": bool(sub.is_forced),
            "created_at": sub.created_at,
        } for sub in subtitle_rows.values()],
        "renditions": [{
            "id": str(r.id), "quality_label": r.quality_label,
            "resolution_width": r.resolution_width, "resolution_height": r.resolution_height,
            "is_vip_only": bool(r.is_vip_only), "is_ready": bool(r.is_ready),
            "video_codec": r.video_codec, "audio_codec": r.audio_codec,
            "playlist_path": r.playlist_path, "size_bytes": r.size_bytes,
        } for r in rendition_rows],
    }
    # Finish the authoritative PostgreSQL decision before waiting on Redis or
    # allowing a response body to stream. The locks held by the subscription
    # read remain active through the full decision, then the connection returns
    # to the pool instead of being pinned for the rest of the HTTP response.
    if hasattr(db, "in_transaction") and db.in_transaction():
        await db.commit()
    if renew_cookie:
        await _sliding_refresh(redis_conn, session_id, ph, ttl, s)
    return {"video": video, "session": s, "principal": p, "principal_user": principal_user,
            "renew_cookie": renew_cookie, "authz_snapshot": snapshot,
            "requires_signed_capability": requires_signed_capability}, None


def session_allows_quality(session: Dict[str, str], subpath: str) -> bool:
    """Entitlement check: requested rendition must be <= session max quality."""
    first = (subpath or "").split("/", 1)[0]
    req = quality_rank(first)
    if req is None:
        return True  # non-quality-scoped asset (subtitles, fonts, poster, root)
    allowed = int(session.get("max_quality_rank") or 0)
    if req > allowed:
        return False
    try:
        listed = json.loads(session.get("allowed_qualities", "[]"))
    except (TypeError, ValueError):
        listed = []
    # Older Redis records predate explicit quality lists and use the rank cap.
    if not listed:
        return True
    listed_ranks = [quality_rank(item) for item in listed if quality_rank(item)]
    # A real source rendition can be below the lowest named ladder rung. It
    # remains playable when it is below the plan's minimum permitted quality.
    return req < min(listed_ranks, default=0) or req in listed_ranks


def build_playback_cookie(secret: str, max_age: int) -> str:
    """Build the Set-Cookie value for the HttpOnly playback credential."""
    parts = [
        f"{settings.PLAYBACK_COOKIE_NAME}={secret}",
        "HttpOnly",
        "SameSite=Lax",
        "Path=/",
        f"Max-Age={max_age}",
    ]
    if settings.SESSION_COOKIE_SECURE:
        parts.append("Secure")
    return "; ".join(parts)
