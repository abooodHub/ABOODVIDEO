"""Secure HLS Playback and Media Delivery Controller.

Two authorization schemes are served by this controller:

1. Session-authorized routes (``/s/{session_id}/...``) — the production path.
   Every watch page creates a short-lived playback session in Redis and an
   HttpOnly ``abood_playback`` cookie. A request is authorized only when BOTH
   the session id in the URL and the cookie secret validate, the video still
   matches live database state, and the requested rendition is within the
   session's entitlement. Copied URLs are therefore visible but not reusable.

2. Legacy opaque-token routes (``/{token}/...``) — kept during the transition
   so watch pages rendered before a deployment keep working until their
   30-minute token TTL lapses. New pages always use sessions.

Media bytes are never proxied through FastAPI in production: authorization
returns lightweight responses carrying ``X-Accel-Redirect`` and nginx serves
the file from the private ``/internal_media/`` location.
"""
import hashlib
import json
import re
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional
from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select, and_, update, text
import redis.asyncio as aioredis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.core.logging import get_logger
from app.core.network import get_real_client_ip
from app.services.geo_access import enforce_geo_policy, trusted_country_code
from app.models.video import Video, VideoSubtitle, VideoFontAsset, PlaybackSession, VideoRendition, VideoVisibility
from app.models.setting import SystemSetting
from app.security.auth import require_owner_or_admin
from app.security.ownership import require_video_owner
from app.security.playback_token import (
    verify_playback_token,
    mask_token_for_logs,
)
from app.security.playback_session import (
    verify_playback_session,
    session_allows_quality,
    mask_session_for_logs,
    quality_rank,
)
from app.services.subtitles import SubtitleService
from app.services import hls_crypto
from app.services.subtitle_protection import get_policy, render_window, WINDOW

logger = get_logger("playback_api")

router = APIRouter(prefix="/playback", tags=["Playback"])


class PlaybackEventRequest(BaseModel):
    event: str  # "start", "heartbeat", "complete"
    position: Optional[float] = 0.0
    duration: Optional[float] = 0.0
    bytes_received: Optional[int] = 0
    quality: Optional[str] = None
    device_type: Optional[str] = None
    referrer: Optional[str] = None


class QualityEvent(BaseModel):
    kind: str = Field(pattern="^(startup|stall|error|playing|switch|switch_failed|hls_error)$")
    milliseconds: int = Field(default=0, ge=0, le=3600000)
    device: str = Field(default="other", max_length=32)
    reason: str | None = Field(default=None, pattern="^(manifest|fragment|network|media|timeout|other)$")
    quality: str | None = Field(default=None, pattern="^(360|480|720|1080|1440|2160)p$")


def escape_m3u8_string(val: Optional[str]) -> str:
    """Sanitize and escape string attributes for HLS playlist tags (RFC 8216)."""
    if not val:
        return ""
    # Strip carriage returns and line feeds to prevent HTTP/playlist splitting
    sanitized = val.replace("\r", "").replace("\n", "")
    # Escape backslashes and double quotes
    sanitized = sanitized.replace("\\", "\\\\").replace('"', '\\"')
    return sanitized


def sanitize_and_resolve_path(base_dir: Path, user_path: str) -> Path:
    """Canonicalize path and enforce strict containment within base_dir.

    Rejects null bytes, percent-encoded traversal, and any resolved path outside base_dir.
    """
    # 1. Reject null bytes
    if "\x00" in user_path:
        raise HTTPException(status_code=400, detail="Invalid path")

    # 2. Decode percent-encoding safely
    try:
        decoded_path = urllib.parse.unquote(user_path)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid path encoding")

    # 3. Quick check for traversal strings
    if ".." in decoded_path or decoded_path.startswith("/") or decoded_path.startswith("\\"):
        raise HTTPException(status_code=403, detail="Path traversal rejected")

    # 4. Canonical path resolution & containment check
    resolved = (base_dir / decoded_path).resolve()
    base_resolved = base_dir.resolve()

    if not resolved.is_relative_to(base_resolved):
        raise HTTPException(status_code=403, detail="Path traversal rejected")

    return resolved


# ---------------------------------------------------------------------------
# Shared media-serving internals
# ---------------------------------------------------------------------------

_M3U8 = "application/vnd.apple.mpegurl"
_PLAYBACK_QUALITY_SETTING = "playback_quality_policy"


def _effective_quality_policy(session: dict, viewer_allowed: set[str]) -> set[str]:
    """Allow verified admin previews to inspect existing renditions. Viewer policy stays unchanged."""
    if (session.get("authorization_type") == "admin"
            and str(session.get("plan", "")).lower() in {"platform_admin", "admin", "owner"}):
        return viewer_allowed | {"360p", "480p", "720p", "1080p", "1440p", "2160p"}
    return viewer_allowed


def _codec_allowed(quality: str, codec: Optional[str], allowed_codecs: set[str] | list[str] | tuple[str, ...]) -> bool:
    """Check codec independently from resolution; unknown metadata fails closed."""
    from app.services.video_codecs import video_codec_family
    family = video_codec_family(codec)
    return family is not None and family in set(allowed_codecs)


def _direct_source_allowed(session: dict, principal: dict, rendition: Optional[VideoRendition],
                           globally_enabled: set[str]) -> bool:
    """Apply plan and codec checks to direct MP4 sources, which have no quality path prefix."""
    if rendition is None or not rendition.is_ready:
        return False
    if rendition.is_vip_only and not _plan_can_access_vip_renditions(principal):
        return False
    rank = int(rendition.resolution_height or 0)
    if not rank:
        return False
    quality = f"{rank}p"
    try:
        allowed = [quality_rank(item) for item in json.loads(session.get("allowed_qualities", "[]"))]
    except (TypeError, ValueError):
        allowed = []
    if not allowed:
        allowed = [int(session.get("max_quality_rank") or 0)]
    cap = max(allowed, default=0)
    if rank > cap:
        return False
    # Imported originals can be below the lowest named rung (for example a
    # 160x90 preview). Permit them when they fit the plan's lowest rung.
    if rank >= 360 and quality not in globally_enabled:
        return False
    try:
        allowed_codecs = json.loads(session.get("allowed_codecs", '["h264","h265"]'))
    except (TypeError, ValueError):
        allowed_codecs = []
    return _codec_allowed(quality, rendition.video_codec, allowed_codecs)


async def _viewer_quality_policy(db: AsyncSession) -> set[str]:
    """Return configured viewer renditions (separate from transcode generation)."""
    row = await db.get(SystemSetting, _PLAYBACK_QUALITY_SETTING)
    return _parse_viewer_quality_policy(row.value if row else None)


def _parse_viewer_quality_policy(value: Optional[str]) -> set[str]:
    """Parse a value already read with the request's authoritative DB snapshot."""
    known = {"360p", "480p", "720p", "1080p", "1440p", "2160p"}
    if value is None:
        return known
    try:
        configured = json.loads(value)
    except (TypeError, ValueError):
        return set()
    if not isinstance(configured, list):
        return set()
    # Encoding availability controls new jobs, independently of existing playback.
    # An invalid stored policy must not grant access to additional renditions.
    return {q for q in configured if isinstance(q, str) and q in known}


def _auth_log(sid: str, video_id: str, asset: str, decision: str, status_code: int) -> None:
    """Privacy-safe playback authorization log line (no cookies/tokens/secrets)."""
    logger.info(
        f"playback_auth session={mask_session_for_logs(sid)} video={video_id} "
        f"asset={asset} decision={decision} status={status_code}"
    )


async def _enforce_legacy_geo(request: Request, db: AsyncSession, redis_conn: aioredis.Redis, token_data: dict) -> None:
    if token_data.get("authorization_type") != "admin":
        await enforce_geo_policy(request, db, redis_conn)


async def _authorize_session(
    request: Request,
    db: AsyncSession,
    redis_conn: aioredis.Redis,
    sid: str,
    asset: str,
) -> dict:
    """Authorize a session-scoped playback request and return its context."""
    secret = request.cookies.get(settings.PLAYBACK_COOKIE_NAME)
    try:
        ctx, reason = await verify_playback_session(db, redis_conn, sid, secret)
    except RedisError as exc:
        # Redis holds the live session capability. If it is unavailable, deny
        # playback with a controlled service error; never infer authorization.
        logger.warning("Playback authorization store unavailable: %s", type(exc).__name__)
        _auth_log(sid, "-", asset, "deny:authorization_store_unavailable", 503)
        raise HTTPException(
            status_code=503,
            detail="Playback authorization is temporarily unavailable",
            headers={"Retry-After": "2"},
        ) from exc
    except SQLAlchemyError as exc:
        # PostgreSQL owns subscription and durable revocation state. A database
        # outage means the current entitlement cannot be established safely.
        logger.warning("Playback authorization database unavailable: %s", type(exc).__name__)
        _auth_log(sid, "-", asset, "deny:authorization_database_unavailable", 503)
        raise HTTPException(
            status_code=503,
            detail="Playback authorization is temporarily unavailable",
            headers={"Retry-After": "2"},
        ) from exc
    if not ctx:
        status = 401 if reason in (
            "missing_credentials", "session_not_found", "session_expired",
            "session_corrupt", "principal_not_found", "principal_expired",
            "principal_mismatch", "video_unavailable", "generation_mismatch",
        ) else 403
        _auth_log(sid, "-", asset, f"deny:{reason}", status)
        raise HTTPException(status_code=status, detail="Playback session invalid or expired")
    # New session URLs require the scoped signed capability in addition to the
    # legacy browser identity cookie. Old, already-issued Redis sessions remain
    # compatible during their short TTL.
    if ctx.get("requires_signed_capability"):
        from app.security.playback_jwt import (
            verify_playback_jwt, playback_jwt_cookie_name, issue_playback_jwt,
            build_playback_jwt_cookie,
        )
        signed = request.cookies.get(playback_jwt_cookie_name(sid))
        claims = verify_playback_jwt(signed or "", video_id=str(ctx["video"].id), session_id=sid)
        if claims is None or claims.get("sub") != (ctx["principal"].get("user_id") or "anonymous"):
            _auth_log(sid, str(ctx["video"].id), asset, "deny:invalid_signed_capability", 401)
            raise HTTPException(status_code=401, detail="Playback capability missing, invalid or expired")
        try:
            current_allowed = set(json.loads(ctx["session"].get("allowed_qualities", "[]")))
        except (TypeError, ValueError):
            current_allowed = set()
        # A signed token can never grant anything beyond the live Redis/DB
        # snapshot. Refresh it transparently as policy versions evolve.
        claim_allowed = set(claims.get("allowedQualities", []))
        try:
            current_codecs = set(json.loads(ctx["session"].get("allowed_codecs", '["h264","h265"]')))
        except (TypeError, ValueError):
            current_codecs = set()
        refresh_due = int(claims.get("exp", 0)) - int(datetime.now(timezone.utc).timestamp()) < 300
        policy_changed = int(claims.get("policyVersion", 0)) != int(ctx["session"].get("policy_version") or 1)
        if (claim_allowed != current_allowed or set(claims.get("allowedCodecs", [])) != current_codecs
                or refresh_due or policy_changed):
            request.state.playback_jwt_cookie_refresh = build_playback_jwt_cookie(
                sid, issue_playback_jwt(
                    user_id=ctx["principal"].get("user_id") or None,
                    video_id=str(ctx["video"].id), session_id=sid,
                    plan=ctx["principal"].get("plan", "free"),
                    allowed_qualities=sorted(current_allowed, key=lambda q: quality_rank(q) or 0),
                    allowed_codecs=sorted(current_codecs),
                    allow_hdr=ctx["session"].get("allow_hdr") == "1",
                    allow_dolby_vision=ctx["session"].get("allow_dolby_vision") == "1",
                    policy_version=int(ctx["session"].get("policy_version") or 1),
                ), settings.PLAYBACK_SESSION_TTL_SECONDS,
            )
    if (ctx["session"].get("authorization_type") == "admin"
            or (ctx["video"].visibility == VideoVisibility.PRIVATE
                and ctx["session"].get("authorization_type") != "wordpress")):
        # Owner previews must retain their live login authority. The separate
        # playback cookie alone must not survive logout or account revocation.
        from app.security.auth import get_current_user
        from app.models.user import UserRole
        user = await get_current_user(request, db)
        if (user.role not in (UserRole.OWNER, UserRole.ADMIN)
                or str(user.id) != ctx["principal"].get("user_id")
                or (user.role != UserRole.ADMIN and ctx["video"].user_id != user.id)):
            raise HTTPException(status_code=403, detail="Playback preview authority is no longer valid")
    else:
        await enforce_geo_policy(
            request, db, redis_conn,
            current_policy=(ctx.get("authz_snapshot") or {}).get("geo_policy"),
        )
    if ctx.get("renew_cookie"):
        # Redis has a sliding lifetime; the browser credential needs the same
        # renewal. Mark it only after live login/ownership/geo checks succeed.
        request.state.playback_cookie_refresh = secret
    if hasattr(db, "in_transaction") and db.in_transaction():
        await db.commit()
    return ctx


async def _enforce_quality(ctx: dict, subpath: str, sid: str, db: AsyncSession) -> None:
    """Server-side rendition entitlement: requested quality must be allowed."""
    session = ctx["session"]
    if not session_allows_quality(session, subpath):
        video = ctx["video"]
        req_rank = quality_rank(subpath.split("/", 1)[0])
        _auth_log(sid, str(video.id), subpath, f"deny:quality_cap:{req_rank}>{session.get('max_quality_rank')}", 403)
        raise HTTPException(status_code=403, detail="Quality not permitted for this session")
    quality = (subpath or "").split("/", 1)[0]
    rank = quality_rank(quality)
    authz_snapshot = ctx.get("authz_snapshot") or {}
    global_allowed = set(authz_snapshot.get("global_allowed") or []) if authz_snapshot else await _viewer_quality_policy(db)
    global_allowed = _effective_quality_policy(session, global_allowed)
    rendition_rows = authz_snapshot.get("renditions") if authz_snapshot else None
    if rank is None and (subpath or "").lower().endswith(".mp4"):
        if rendition_rows is not None:
            source_data = next((row for row in rendition_rows if row.get("quality_label") == "source"), None)
            source_rendition = SimpleNamespace(**source_data) if source_data else None
        else:
            source_rendition = await db.scalar(select(VideoRendition).where(
                VideoRendition.video_id == ctx["video"].id,
                VideoRendition.quality_label == "source",
                VideoRendition.is_ready.is_(True),
            ))
        if not _direct_source_allowed(session, ctx.get("principal", {}), source_rendition, global_allowed):
            _auth_log(sid, str(ctx["video"].id), subpath, "deny:direct_source_policy", 403)
            raise HTTPException(status_code=403, detail="Source playback is not permitted for this plan")
        return
    canonical_quality = f"{rank}p" if rank else quality
    if rank is not None and canonical_quality not in global_allowed:
        _auth_log(sid, str(ctx["video"].id), subpath, f"deny:viewer_quality_policy:{canonical_quality}", 403)
        raise HTTPException(status_code=403, detail="This quality is disabled by platform policy")
    if rendition_rows is not None:
        rendition_data = next((row for row in rendition_rows if row.get("quality_label") == quality), None)
        rendition = SimpleNamespace(**rendition_data) if rendition_data else None
    else:
        rendition = await db.scalar(select(VideoRendition).where(
            VideoRendition.video_id == ctx["video"].id,
            VideoRendition.quality_label == quality,
            VideoRendition.is_ready.is_(True),
        ))
    if rendition and rendition.is_vip_only and not _plan_can_access_vip_renditions(ctx.get("principal")):
        _auth_log(sid, str(ctx["video"].id), subpath, "deny:vip_rendition", 403)
        raise HTTPException(status_code=403, detail="VIP entitlement required for this rendition")
    try:
        allowed_codecs = json.loads(session.get("allowed_codecs", '["h264","h265"]'))
    except (TypeError, ValueError):
        allowed_codecs = []
    # Codec entitlement applies only to rendition media. Non-quality assets
    # (subtitles, fonts, posters, keys, etc.) do not carry a video codec and
    # must remain available when the plan permits the rendition itself.
    if rank is not None and not _codec_allowed(quality, rendition.video_codec if rendition else None, allowed_codecs):
        _auth_log(sid, str(ctx["video"].id), subpath, "deny:free_codec_policy", 403)
        raise HTTPException(status_code=403, detail="Video codec is not permitted for this plan")



def _filter_master_variants(master_text: str, max_rank: Optional[int], denied_ranks: Optional[set[int]] = None,
                            allowed_ranks: Optional[set[int]] = None, h264_only: bool = False,
                            allowed_codecs: Optional[set[str]] = None) -> str:
    """Remove renditions above the session's entitlement from the master playlist."""
    lines = master_text.splitlines()
    out = []
    skip_next_uri = False
    skip_h264_variant = False
    for line in lines:
        if line.startswith("#EXT-X-STREAM-INF:"):
            m = re.search(r"RESOLUTION=\d+x(\d+)", line)
            height = int(m.group(1)) if m else None
            stream_line = line.lower()
            skip_h264_variant = h264_only and any(codec in stream_line for codec in ("hvc1", "hev1", "h265"))
            codec_denied = False
            if allowed_codecs is not None:
                is_h264 = any(codec in stream_line for codec in ("avc1", "avc3", "h264"))
                is_h265 = any(codec in stream_line for codec in ("hvc1", "hev1", "h265", "hevc"))
                codec_denied = (is_h264 and "h264" not in allowed_codecs) or (is_h265 and "h265" not in allowed_codecs)
            if height and ((max_rank is not None and height > max_rank)
                           or height in (denied_ranks or set())
                           or (allowed_ranks is not None and height not in allowed_ranks)
                           or skip_h264_variant or codec_denied):
                skip_next_uri = True
                continue
        if skip_next_uri:
            skip_next_uri = False
            if line.startswith("#"):
                out.append(line)
            continue
        out.append(line)
    return "\n".join(out) + "\n"



async def _build_master_playlist(
    db: AsyncSession,
    video: Video,
    active_gen_id: uuid.UUID,
    max_quality_rank: Optional[int] = None,
    allow_vip_renditions: bool = True,
    allowed_ranks: Optional[set[int]] = None,
    h264_only: bool = False,
    allowed_codecs: Optional[set[str]] = None,
    available_renditions: Optional[list[Any]] = None,
    available_subtitles: Optional[list[Any]] = None,
) -> str:
    """Dynamically build the master playlist with subtitle integration."""
    master_disk_path = (
        Path(settings.STORAGE_VIDEOS_PATH)
        / str(video.id)
        / "generations"
        / str(active_gen_id)
        / "master.m3u8"
    )

    from app.services.object_storage import hydrate
    from app.services.storage_recovery import restore_private
    await restore_private(db, video.id, active_gen_id, "metadata.json")
    if not master_disk_path.exists():
        await hydrate(db, video.id, active_gen_id, "master.m3u8")
    if not master_disk_path.exists():
        logger.error(f"Master playlist missing on disk: {master_disk_path}")
        raise HTTPException(status_code=404, detail="Master playlist missing")

    raw_master = master_disk_path.read_text(encoding="utf-8")

    denied_vip_ranks: set[int] = set()
    if not allow_vip_renditions:
        if available_renditions is not None:
            denied_vip_ranks = {
                int(row.resolution_height) for row in available_renditions
                if getattr(row, "is_vip_only", False) and getattr(row, "resolution_height", None)
            }
        else:
            vip_rows = await db.execute(select(VideoRendition.resolution_height).where(
                VideoRendition.video_id == video.id,
                VideoRendition.is_ready.is_(True),
                VideoRendition.is_vip_only.is_(True),
            ))
            denied_vip_ranks = {int(row[0]) for row in vip_rows.all() if row[0]}
    if max_quality_rank or denied_vip_ranks or allowed_ranks is not None or h264_only or allowed_codecs is not None:
        raw_master = _filter_master_variants(raw_master, max_quality_rank, denied_vip_ranks,
                                             allowed_ranks, h264_only, allowed_codecs)

    # Fetch active playable subtitles
    if available_subtitles is None:
        subs_stmt = (
            select(VideoSubtitle)
            .where(
                and_(
                    VideoSubtitle.video_id == video.id,
                    VideoSubtitle.is_playable == True,
                    VideoSubtitle.webvtt_path.is_not(None),
                )
            )
            .order_by(VideoSubtitle.is_default.desc(), VideoSubtitle.created_at.asc())
        )
        subs_res = await db.execute(subs_stmt)
        subtitles = subs_res.scalars().all()
    else:
        subtitles = available_subtitles

    if not subtitles:
        return raw_master if raw_master.endswith("\n") else raw_master + "\n"

    # Inject subtitle declarations into master playlist
    subtitle_lines = []
    for sub in subtitles:
        def_flag = "YES" if sub.is_default else "NO"
        forced_flag = "YES" if sub.is_forced else "NO"
        sub_uri = f"subtitles/{sub.id}/index.m3u8"
        safe_label = escape_m3u8_string(sub.label)
        safe_lang = escape_m3u8_string(sub.language_code)
        subtitle_lines.append(
            f'#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="{safe_label}",'
            f'DEFAULT={def_flag},AUTOSELECT=YES,FORCED={forced_flag},LANGUAGE="{safe_lang}",'
            f'URI="{sub_uri}"'
        )

    master_lines = raw_master.splitlines()
    new_master_lines = []
    inserted_subs = False

    for line in master_lines:
        if line.startswith("#EXT-X-STREAM-INF:") and not inserted_subs:
            new_master_lines.extend(subtitle_lines)
            new_master_lines.append("")
            inserted_subs = True

        if line.startswith("#EXT-X-STREAM-INF:"):
            if 'SUBTITLES="subs"' not in line:
                line = f'{line},SUBTITLES="subs"'
        new_master_lines.append(line)

    return "\n".join(new_master_lines) + "\n"



def _variant_playlist_response(ctx: dict, sid: str, subpath: str, resolved_file: Path) -> Response:
    """Serve a variant playlist, injecting the protected key tag when encrypted."""
    video = ctx["video"]
    active_gen_id = uuid.UUID(ctx["session"]["generation_id"])
    raw = resolved_file.read_text(encoding="utf-8")
    if hls_crypto.generation_is_encrypted(video.id, active_gen_id):
        key_uri = f"/api/v1/playback/s/{sid}/key"
        raw = hls_crypto.inject_key_tag(raw, key_uri)
    _auth_log(sid, str(video.id), subpath, "allow", 200)
    return Response(
        content=raw,
        media_type=_M3U8,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


def _media_file_response(video: Video, resolved_file: Path, internal_redirect: str, sid: str = "", subpath: str = "", playback_kbps: int = 0) -> Response:
    """Content-typed, cache-controlled media response via X-Accel-Redirect or direct file."""
    ext = resolved_file.suffix.lower()
    if ext == ".m3u8":
        media_type = _M3U8
        cache_header = "no-cache, no-store, must-revalidate"
    elif ext == ".ts":
        media_type = "video/mp2t"
        cache_header = "private, no-transform, max-age=86400"
    elif ext == ".vtt":
        media_type = "text/vtt"
        cache_header = "private, no-transform, max-age=86400"
    elif ext in (".ass", ".ssa"):
        media_type = "text/x-ssa; charset=utf-8"
        cache_header = "private, no-transform, max-age=86400"
    elif ext == ".ttf":
        media_type = "font/ttf"
        cache_header = "private, no-transform, max-age=86400, immutable"
    elif ext == ".otf":
        media_type = "font/otf"
        cache_header = "private, no-transform, max-age=86400, immutable"
    elif ext == ".woff2":
        media_type = "font/woff2"
        cache_header = "private, no-transform, max-age=86400, immutable"
    elif ext == ".mp4":
        media_type = "video/mp4"
        cache_header = "private, no-transform, no-cache"
    elif ext in (".key", ".bin"):
        media_type = "application/octet-stream"
        cache_header = "private, no-store, max-age=0"
    elif ext == ".webp":
        media_type = "image/webp"
        cache_header = "private, no-transform, max-age=86400"
    else:
        media_type = "application/octet-stream"
        cache_header = "no-cache"

    headers = {
        "Content-Type": media_type,
        "Cache-Control": cache_header,
        "X-Content-Type-Options": "nosniff",
    }
    if playback_kbps > 0:
        # Nginx applies this to this individual internal-redirect response.
        # It is deliberately described as per response, not an aggregate cap.
        headers["X-Accel-Limit-Rate"] = str(playback_kbps * 125)

    if sid:
        _auth_log(sid, str(video.id), subpath, "allow", 200)

    # Production delivery via Nginx X-Accel-Redirect
    if settings.SERVE_MEDIA_VIA_NGINX:
        headers["X-Accel-Redirect"] = internal_redirect
        return Response(status_code=200, headers=headers)
    # Fallback for direct testing when Nginx reverse proxy is not in front
    return FileResponse(path=str(resolved_file), media_type=media_type, headers=headers)


async def _resolve_generation_asset(ctx: dict, subpath: str, db):
    """Resolve a generation-scoped asset path with traversal protection."""
    video = ctx["video"]
    active_gen_id = uuid.UUID(ctx["session"]["generation_id"])

    if subpath.startswith("subtitles/"):
        rel_sub = subpath[len("subtitles/"):]
        base_dir = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / "subtitles"
        resolved = sanitize_and_resolve_path(base_dir, rel_sub)
        internal = f"/internal_media/{video.id}/subtitles/{rel_sub}"
    else:
        base_dir = (
            Path(settings.STORAGE_VIDEOS_PATH)
            / str(video.id)
            / "generations"
            / str(active_gen_id)
        )
        resolved = sanitize_and_resolve_path(base_dir, subpath)
        internal = f"/internal_media/{video.id}/generations/{active_gen_id}/{subpath}"

    if not subpath.startswith("subtitles/") and not resolved.is_file():
        from app.services.object_storage import hydrate
        try:
            await hydrate(db, video.id, active_gen_id, subpath)
        except ValueError:
            raise HTTPException(403, "Invalid asset path")
    if not resolved.exists() or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Asset not found")
    return resolved, internal


async def _serve_subtitle_file(
    db: AsyncSession,
    video: Video,
    subtitle_id: uuid.UUID,
    sid: str = "",
) -> Response:
    """Serve authorized raw subtitle file (ASS/SSA or VTT) via internal redirect."""
    stmt = select(VideoSubtitle).where(
        and_(
            VideoSubtitle.id == subtitle_id,
            VideoSubtitle.video_id == video.id,
        )
    )
    result = await db.execute(stmt)
    sub = result.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subtitle not found")

    if sub.generation_id:
        base_dir = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / "generations" / str(sub.generation_id)
        resolved_file = sanitize_and_resolve_path(base_dir, sub.source_path)
        internal_redirect = f"/internal_media/{video.id}/generations/{sub.generation_id}/{sub.source_path}"
    else:
        base_dir = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / "subtitles"
        resolved_file = sanitize_and_resolve_path(base_dir, Path(sub.source_path).name)
        internal_redirect = f"/internal_media/{video.id}/subtitles/{Path(sub.source_path).name}"

    if sub.generation_id and not resolved_file.is_file():
        from app.services.object_storage import hydrate
        await hydrate(db, video.id, sub.generation_id, sub.source_path)
    if not resolved_file.exists() or not resolved_file.is_file():
        raise HTTPException(status_code=404, detail="Subtitle file missing on disk")

    ext = resolved_file.suffix.lower()
    if ext in (".ass", ".ssa") and (await get_policy(db))["enabled"]:
        raise HTTPException(status_code=403, detail="Use the protected subtitle window endpoint")
    media_type = "text/x-ssa; charset=utf-8" if ext in (".ass", ".ssa") else "text/vtt; charset=utf-8"
    headers = {
        "Content-Type": media_type,
        "Cache-Control": "private, no-transform, max-age=86400",
        "X-Content-Type-Options": "nosniff",
    }
    if sid:
        _auth_log(sid, str(video.id), f"subtitles/{subtitle_id}/file", "allow", 200)
    if hasattr(db, "in_transaction") and db.in_transaction():
        await db.commit()
    if settings.SERVE_MEDIA_VIA_NGINX:
        headers["X-Accel-Redirect"] = internal_redirect
        return Response(status_code=200, headers=headers)
    return FileResponse(path=str(resolved_file), media_type=media_type, headers=headers)


async def _serve_font_asset(
    db: AsyncSession,
    video: Video,
    font_asset_id: uuid.UUID,
    active_gen_id: uuid.UUID,
    sid: str = "",
) -> Response:
    """Serve authorized font binary for true ASS subtitle rendering."""
    stmt = select(VideoFontAsset).where(
        and_(
            VideoFontAsset.id == font_asset_id,
            VideoFontAsset.video_id == video.id,
        )
    )
    result = await db.execute(stmt)
    font_asset = result.scalar_one_or_none()
    if not font_asset:
        raise HTTPException(status_code=404, detail="Font asset not found")

    gen_id = font_asset.generation_id or active_gen_id
    base_dir = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / "generations" / str(gen_id)
    resolved_file = sanitize_and_resolve_path(base_dir, font_asset.relative_path)
    internal_redirect = f"/internal_media/{video.id}/generations/{gen_id}/{font_asset.relative_path}"

    if not resolved_file.is_file():
        from app.services.object_storage import hydrate
        await hydrate(db, video.id, gen_id, font_asset.relative_path)
    if not resolved_file.exists() or not resolved_file.is_file():
        raise HTTPException(status_code=404, detail="Font binary missing on disk")

    ext = resolved_file.suffix.lower()
    media_type = "font/otf" if ext == ".otf" else "font/ttf"
    headers = {
        "Content-Type": media_type,
        "Cache-Control": "private, no-transform, max-age=86400, immutable",
        "X-Content-Type-Options": "nosniff",
    }
    if sid:
        _auth_log(sid, str(video.id), f"fonts/{font_asset_id}", "allow", 200)
    if hasattr(db, "in_transaction") and db.in_transaction():
        await db.commit()
    if settings.SERVE_MEDIA_VIA_NGINX:
        headers["X-Accel-Redirect"] = internal_redirect
        return Response(status_code=200, headers=headers)
    return FileResponse(path=str(resolved_file), media_type=media_type, headers=headers)


async def _track_event(
    db: AsyncSession,
    request: Request,
    video: Video,
    body: PlaybackEventRequest,
    viewer_key: str,
    traffic_cache=None,
) -> dict:
    """Privacy-conscious viewer playback analytics tracking."""
    client_ip = get_real_client_ip(request)
    ip_hash = hashlib.sha256(f"{client_ip}:{settings.SECRET_KEY}".encode()).hexdigest()
    user_agent = request.headers.get("User-Agent", "")[:128]

    # Lock the logical session before its first row exists. Row locks alone cannot
    # serialize concurrent first heartbeats, and each update must see fresh totals.
    lock_key = int.from_bytes(hashlib.sha256(viewer_key.encode()).digest()[:8], "big", signed=True)
    await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
    stmt = select(PlaybackSession).where(PlaybackSession.session_id == viewer_key).execution_options(populate_existing=True)
    result = await db.execute(stmt)
    session_rec = result.scalar_one_or_none()

    now = datetime.now(timezone.utc)

    # Extract referrer domain safely
    raw_ref = body.referrer or request.headers.get("referer") or request.headers.get("origin") or ""
    referrer_domain = None
    if raw_ref:
        try:
            from urllib.parse import urlparse
            parsed = urlparse(raw_ref)
            referrer_domain = parsed.netloc or parsed.path.split("/")[0]
            if ":" in referrer_domain:
                referrer_domain = referrer_domain.split(":")[0]
        except Exception:
            referrer_domain = None

    if not session_rec:
        session_rec = PlaybackSession(
            id=uuid.uuid4(),
            video_id=video.id,
            session_id=viewer_key,
            ip_hash=ip_hash,
            country_code=trusted_country_code(request),
            user_agent_short=user_agent,
            started_at=now,
            last_heartbeat_at=now,
            duration_seconds=max(body.duration or 0.0, 0.0),
            bytes_served=max(body.bytes_received or 0, 0),
            is_completed=False,
            quality=(body.quality or "Auto")[:32] if body.quality else None,
            device_type=(body.device_type or "desktop")[:32] if body.device_type else None,
            referrer_domain=referrer_domain[:255] if referrer_domain else None,
        )
        db.add(session_rec)
    else:
        session_rec.last_heartbeat_at = now
        session_rec.duration_seconds += max(body.duration or 0.0, 0.0)
        session_rec.bytes_served += max(body.bytes_received or 0, 0)
        if body.quality:
            session_rec.quality = body.quality[:32]
        if body.device_type:
            session_rec.device_type = body.device_type[:32]
        if not session_rec.country_code:
            session_rec.country_code = trusted_country_code(request)
        if referrer_domain and not session_rec.referrer_domain:
            session_rec.referrer_domain = referrer_domain[:255]

    # Track bandwidth bytes on video record
    if body.bytes_received and body.bytes_received > 0:
        await db.execute(
            update(Video)
            .where(Video.id == video.id)
            .values(bandwidth_bytes=Video.bandwidth_bytes + int(body.bytes_received))
        )

    # View count threshold logic: minimum 10s playback (or 50% for very short video)
    threshold = min(10.0, (video.source_duration_seconds or 10.0) * 0.5)
    if not session_rec.is_completed and session_rec.duration_seconds >= threshold:
        session_rec.is_completed = True
        await db.execute(
            update(Video)
            .where(Video.id == video.id)
            .values(view_count=Video.view_count + 1)
        )

    owner_id = video.user_id if traffic_cache is not None else None
    await db.commit()
    if traffic_cache is not None and body.bytes_received and body.bytes_received > 0:
        try:
            pipe = traffic_cache.pipeline(transaction=False)
            for scope in ("all", owner_id):
                if scope is None:
                    continue
                key = f"analytics:traffic:{scope}:{int(now.timestamp()) // 5}"
                pipe.incrby(key, body.bytes_received)
                pipe.expire(key, 60)
            await pipe.execute()
        except RedisError:
            pass  # The durable event is already committed.
    return {"status": "ok", "duration": session_rec.duration_seconds}


# ---------------------------------------------------------------------------
# Session-authorized routes (production path) — declared first so they win
# routing over the legacy `/{token}/{subpath:path}` catch-all.
# ---------------------------------------------------------------------------

@router.get("/s/{sid}/master.m3u8")
async def session_master_playlist(
    sid: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Session-authorized master playlist, filtered to entitled renditions."""
    ctx = await _authorize_session(request, db, redis_conn, sid, "master.m3u8")
    video: Video = ctx["video"]
    max_rank = int(ctx["session"].get("max_quality_rank") or 0) or None
    authz_snapshot = ctx.get("authz_snapshot") or {}
    global_allowed = set(authz_snapshot.get("global_allowed") or []) if authz_snapshot else await _viewer_quality_policy(db)
    global_allowed = _effective_quality_policy(ctx["session"], global_allowed)
    global_denied = {quality_rank(q) for q in {"360p", "480p", "720p", "1080p", "1440p", "2160p"} - global_allowed}
    # _build_master_playlist filters VIP and session max rank; also remove
    # globally hidden renditions before returning the master playlist.
    try:
        allowed_labels = json.loads(ctx["session"].get("allowed_qualities", "[]"))
    except (TypeError, ValueError):
        allowed_labels = []
    allowed_label_ranks = {quality_rank(q) for q in allowed_labels if quality_rank(q)} if allowed_labels else None
    if authz_snapshot.get("renditions") is not None:
        available_rows = [SimpleNamespace(**row) for row in authz_snapshot["renditions"]]
    else:
        available_rows = (await db.scalars(select(VideoRendition).where(
            VideoRendition.video_id == video.id, VideoRendition.is_ready.is_(True)
        ))).all()
    allowed_ranks = {
        int(r.resolution_height) for r in available_rows
        if r.resolution_height
        and (allowed_label_ranks is None
             or quality_rank(r.quality_label) in allowed_label_ranks
             or (quality_rank(r.quality_label) is not None
                 and quality_rank(r.quality_label) < min(allowed_label_ranks, default=0))
             or (quality_rank(r.quality_label) is None
                 and int(r.resolution_height) <= max(allowed_label_ranks, default=0)))
    }
    content = await _build_master_playlist(
        db, video, video.active_generation_id, max_rank,
        allow_vip_renditions=_plan_can_access_vip_renditions(ctx.get("principal")),
        allowed_ranks=allowed_ranks,
        allowed_codecs=set(json.loads(ctx["session"].get("allowed_codecs", '["h264","h265"]'))),
        available_renditions=available_rows,
        available_subtitles=[SimpleNamespace(**row) for row in authz_snapshot.get("subtitles", [])],
    )
    denied_heights = {r.resolution_height for r in available_rows
                      if quality_rank(r.quality_label) in global_denied and r.resolution_height}
    content = _filter_master_variants(content, None, denied_heights)
    if hasattr(db, "in_transaction") and db.in_transaction():
        await db.commit()
    _auth_log(sid, str(video.id), "master.m3u8", "allow", 200)
    return Response(
        content=content,
        media_type=_M3U8,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@router.get("/s/{sid}/policy")
async def session_playback_policy(
    sid: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Expose only the current viewer's live quality labels for player UI refresh."""
    ctx = await _authorize_session(request, db, redis_conn, sid, "policy")
    snapshot = ctx.get("authz_snapshot") or {}
    renditions = snapshot.get("renditions") or []
    allowed = set(json.loads(ctx["session"].get("allowed_qualities", "[]")))
    codecs = set(json.loads(ctx["session"].get("allowed_codecs", '[]')))
    global_allowed = _effective_quality_policy(ctx["session"], set(snapshot.get("global_allowed") or []))
    ranks = sorted({quality_rank(row.get("quality_label")) or int(row.get("resolution_height") or 0)
                    for row in renditions} - {0})
    allowed_ranks = {quality_rank(value) for value in allowed if quality_rank(value)}
    minimum = min(allowed_ranks, default=0)
    plan = str(ctx["session"].get("plan", "free")).lower()
    available, locked = [], []
    for rank in ranks:
        label = f"{rank}p"
        rows = [row for row in renditions
                if (quality_rank(row.get("quality_label")) or int(row.get("resolution_height") or 0)) == rank]
        codec_ok = any(_codec_allowed(label, row.get("video_codec"), codecs) for row in rows)
        policy_ok = label in global_allowed and (rank in allowed_ranks or (minimum and rank < minimum))
        vip_only = any(row.get("is_vip_only") for row in rows)
        (available if policy_ok and codec_ok and (plan in {"vip", "owner", "admin", "platform_admin"} or not vip_only) else locked).append(label)
    return Response(
        content=json.dumps({"availableQualities": available, "lockedQualities": locked, "plan": plan}),
        media_type="application/json",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )
@router.get("/direct-download/{video_id}")
async def admin_direct_download(
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_owner_or_admin),
):
    """Owner/admin source download with the configured Nginx response limit."""
    video = await db.scalar(select(Video).where(Video.id == video_id, Video.trashed_at.is_(None)))
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    require_video_owner(video, current_user)
    from app.services.drive_service import DriveService
    if not await DriveService.get_effective_download_policy(db, video):
        raise HTTPException(status_code=403, detail="Download disabled by policy")
    source = Path(video.source_path or "")
    if not video.source_path or not source.is_file():
        raise HTTPException(status_code=404, detail="Source file is unavailable")
    from app.api.v1.admin_transfer_settings import get_transfer_policy
    policy = await get_transfer_policy(db)
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    if policy["playback_kbps"] > 0:
        headers["X-Accel-Limit-Rate"] = str(policy["playback_kbps"] * 125)
    filename = Path(video.source_filename or source.name).name
    return FileResponse(path=str(source), media_type="application/octet-stream", filename=filename, headers=headers)


@router.get("/s/{sid}/subtitles/{sub_id}/index.m3u8")
async def session_subtitle_media_playlist(
    sid: str,
    sub_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Session-authorized WebVTT subtitle media playlist."""
    ctx = await _authorize_session(request, db, redis_conn, sid, f"subtitles/{sub_id}/index.m3u8")
    video: Video = ctx["video"]
    stmt = select(VideoSubtitle).where(
        and_(
            VideoSubtitle.id == sub_id,
            VideoSubtitle.video_id == video.id,
            VideoSubtitle.is_playable == True,
            VideoSubtitle.webvtt_path.is_not(None),
        )
    )
    result = await db.execute(stmt)
    sub = result.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subtitle not found")

    duration = float(video.source_duration_seconds or 10.0)
    playlist_content = SubtitleService.generate_hls_subtitle_playlist(
        duration_seconds=duration,
        vtt_filename=f"../{sub.id}.vtt",
    )
    if hasattr(db, "in_transaction") and db.in_transaction():
        await db.commit()
    _auth_log(sid, str(video.id), f"subtitles/{sub_id}/index.m3u8", "allow", 200)
    return Response(
        content=playlist_content,
        media_type=_M3U8,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@router.get("/s/{sid}/subtitles/{subtitle_id}/file")
async def session_subtitle_file(
    sid: str,
    subtitle_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Session-authorized raw ASS/SSA/VTT subtitle bytes."""
    ctx = await _authorize_session(request, db, redis_conn, sid, f"subtitles/{subtitle_id}/file")
    return await _serve_subtitle_file(db, ctx["video"], subtitle_id, sid)


@router.get("/s/{sid}/fonts/{font_asset_id}")
async def session_font_asset(
    sid: str,
    font_asset_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Session-authorized font binary for ASS rendering."""
    ctx = await _authorize_session(request, db, redis_conn, sid, f"fonts/{font_asset_id}")
    active_gen_id = uuid.UUID(ctx["session"]["generation_id"])
    return await _serve_font_asset(db, ctx["video"], font_asset_id, active_gen_id, sid)


@router.get("/s/{sid}/key")
async def session_hls_key(
    sid: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Session-authorized AES-128 key delivery (encrypted generations only)."""
    ctx = await _authorize_session(request, db, redis_conn, sid, "key")
    video: Video = ctx["video"]
    active_gen_id = uuid.UUID(ctx["session"]["generation_id"])
    from app.services.storage_recovery import restore_private
    await restore_private(db, video.id, active_gen_id, "metadata.json")
    await restore_private(db, video.id, active_gen_id, "hls.key")
    key = hls_crypto.get_generation_key(video.id, active_gen_id)
    if not key:
        raise HTTPException(status_code=404, detail="No encryption key for this media")
    _auth_log(sid, str(video.id), "key", "allow", 200)
    return Response(
        content=key,
        media_type="application/octet-stream",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/s/{sid}/event")
async def session_track_event(
    sid: str,
    body: PlaybackEventRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Session-authorized playback analytics."""
    ctx = await _authorize_session(request, db, redis_conn, sid, "event")
    video: Video = ctx["video"]
    viewer_key = f"pb_{sid[:12]}_{video.id}"
    return await _track_event(db, request, video, body, viewer_key, redis_conn)


class PlaybackByteReport(BaseModel):
    qualities: dict[str, int] = Field(default_factory=dict, max_length=6)


@router.post("/s/{sid}/insights")
async def playback_byte_report(sid: str, body: PlaybackByteReport, request: Request,
                                db: AsyncSession = Depends(get_db), redis_conn=Depends(get_redis)):
    from app.services.playback_insights import record_insight, QUALITIES
    from app.core.redis import get_cache_client
    ctx = await _authorize_session(request, db, redis_conn, sid, "insights")
    if any(k not in QUALITIES or v < 0 or v > 536870912 for k, v in body.qualities.items()):
        raise HTTPException(422, "Invalid quality report")
    cache = get_cache_client()
    try:
        key = "insights:rate:" + hashlib.sha256(sid.encode()).hexdigest()
        count = await cache.incr(key)
        if count == 1:
            await cache.expire(key, 60)
        if count > 30:
            raise HTTPException(429, "Telemetry rate exceeded")
        await record_insight(cache, ctx["video"].user_id, quality_bytes=body.qualities, video_id=ctx["video"].id)
    except RedisError:
        raise HTTPException(503, "Telemetry unavailable")
    return {"ok": True}


class ViewerProgressUpdate(BaseModel):
    position: float = Field(ge=0, le=604800, allow_inf_nan=False)
    duration: float = Field(gt=0, le=604800, allow_inf_nan=False)
    sequence: int = Field(ge=1, le=2147483647)


@router.get("/s/{sid}/progress")
async def read_viewer_progress(sid: str, request: Request, response: Response,
                                db: AsyncSession = Depends(get_db), redis_conn=Depends(get_redis)):
    from app.services.viewer_progress import get_progress
    ctx = await _authorize_session(request, db, redis_conn, sid, "progress")
    response.headers["Cache-Control"] = "private, no-store"
    return await get_progress(db, ctx["session"], ctx["video"].id)


@router.put("/s/{sid}/progress")
async def write_viewer_progress(sid: str, body: ViewerProgressUpdate, request: Request,
                                 db: AsyncSession = Depends(get_db), redis_conn=Depends(get_redis)):
    from app.services.viewer_progress import save_progress
    ctx = await _authorize_session(request, db, redis_conn, sid, "progress")
    try:
        return await save_progress(db, ctx["session"], sid, ctx["video"], body.position, body.duration, body.sequence)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/s/{sid}/qoe")
async def session_quality_event(sid: str, body: QualityEvent, request: Request,
                                db: AsyncSession = Depends(get_db),
                                redis_conn: aioredis.Redis = Depends(get_redis)):
    ctx = await _authorize_session(request, db, redis_conn, sid, "event")
    from app.services.monitoring import record
    from app.core.redis import get_cache_client
    cache = get_cache_client()
    try:
        key = "qoe:rate:" + hashlib.sha256(sid.encode()).hexdigest()
        count = await cache.incr(key)
        if count == 1:
            await cache.expire(key, 60)
        if count > 120:
            raise HTTPException(429, "Quality telemetry rate exceeded")
        await record(cache, ctx["video"].id, trusted_country_code(request),
                     body.device, body.kind, body.milliseconds)
        from app.services.playback_insights import record_insight
        await record_insight(cache, ctx["video"].user_id, body.kind, body.milliseconds,
                             video_id=ctx["video"].id, reason=body.reason, quality=body.quality)
    except RedisError:
        raise HTTPException(503, "Quality telemetry unavailable")
    return {"ok": True}


@router.get("/s/{sid}/subtitles/{subtitle_id}/window")
async def session_subtitle_window(
    sid: str, subtitle_id: uuid.UUID, request: Request, index: int = 0,
    db: AsyncSession = Depends(get_db), redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Return overlapping ASS events in their original time coordinates."""
    ctx = await _authorize_session(request, db, redis_conn, sid, f"subtitles/{subtitle_id}/window")
    return await _subtitle_window(db, redis_conn, ctx["video"], sid, subtitle_id, index)


async def _subtitle_window(db, redis_conn, video, sid, subtitle_id, index):
    policy = await get_policy(db)
    if not policy["enabled"]:
        return Response(content='{"mode":"original"}', media_type="application/json",
                        headers={"Cache-Control": "no-store"})
    if index < 0 or index > 100000:
        raise HTTPException(status_code=400, detail="Invalid subtitle window")
    try:
        key = "subtitle:windows:" + hashlib.sha256(sid.encode()).hexdigest()
        async with redis_conn.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, 60, nx=True)
            count, _ = await pipe.execute()
        if count > 90:
            raise HTTPException(status_code=429, detail="Subtitle request limit exceeded",
                                headers={"Retry-After": "60"})
    except RedisError:
        raise HTTPException(status_code=503, detail="Subtitle protection unavailable")
    sub = (await db.execute(select(VideoSubtitle).where(
        VideoSubtitle.id == subtitle_id, VideoSubtitle.video_id == video.id,
        VideoSubtitle.is_playable == True,
    ))).scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subtitle not found")
    if sub.generation_id:
        base = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / "generations" / str(sub.generation_id)
        path = sanitize_and_resolve_path(base, sub.source_path)
    else:
        base = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / "subtitles"
        path = sanitize_and_resolve_path(base, Path(sub.source_path).name)
    if sub.generation_id and not path.is_file():
        from app.services.object_storage import hydrate
        await hydrate(db, video.id, sub.generation_id, sub.source_path)
    if path.suffix.lower() not in (".ass", ".ssa") or not path.is_file():
        raise HTTPException(status_code=404, detail="ASS subtitle not found")
    try:
        content = render_window(path, index)
    except (ValueError, UnicodeError, OSError):
        raise HTTPException(status_code=422, detail="Unsupported ASS format")
    from fastapi.responses import JSONResponse
    return JSONResponse({"mode": "window", "content": content, "seconds": WINDOW,
                         "allow_font_choice": policy["allow_font_choice"],
                         "dialogue_styles": policy["dialogue_styles"]},
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/{token_or_video_id}/subtitles/{subtitle_id}/window")
async def legacy_subtitle_window(
    token_or_video_id: str, subtitle_id: uuid.UUID, request: Request, index: int = 0,
    token: Optional[str] = None, db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    try:
        expected = uuid.UUID(token_or_video_id)
        actual = token or request.headers.get("X-Playback-Token") or request.query_params.get("token")
    except ValueError:
        expected, actual = None, token_or_video_id
    if not actual:
        raise HTTPException(status_code=401, detail="Playback token required")
    data = await verify_playback_token(db, redis_conn, actual)
    if not data:
        raise HTTPException(status_code=404, detail="Media not found or expired")
    await _enforce_legacy_geo(request, db, redis_conn, data)
    if expected and data["video"].id != expected:
        raise HTTPException(status_code=403, detail="Token mismatch for video")
    return await _subtitle_window(db, redis_conn, data["video"], actual, subtitle_id, index)


class FontLookup(BaseModel):
    names: list[str] = Field(default_factory=list, max_length=64)


async def _library_subtitle(db, video_id, subtitle_id):
    sub = await db.scalar(select(VideoSubtitle).where(
        VideoSubtitle.id == subtitle_id, VideoSubtitle.video_id == video_id,
        VideoSubtitle.is_playable.is_(True)))
    if not sub or (sub.format or "").lower() not in ("ass", "ssa"):
        raise HTTPException(status_code=404, detail="ASS subtitle not found")


async def _library_response(db, video_id, subtitle_id, names=None, digest=None):
    from app.services import font_library
    from fastapi.responses import JSONResponse
    await _library_subtitle(db, video_id, subtitle_id)
    if digest is not None:
        path = font_library.font_path(digest)
        if not path:
            raise HTTPException(status_code=404, detail="Font not found")
        return FileResponse(path, media_type="font/otf" if path.suffix == ".otf" else "font/ttf",
                            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
    if len(names or []) > 64 or any(len(n) > 255 for n in (names or [])):
        raise HTTPException(status_code=400, detail="Invalid font names")
    return JSONResponse({"fonts": font_library.lookup(names or [])}, headers={"Cache-Control": "no-store"})


@router.post("/s/{sid}/subtitles/{subtitle_id}/library-fonts")
async def session_library_fonts(sid: str, subtitle_id: uuid.UUID, request: Request,
                                body: FontLookup,
                                db: AsyncSession = Depends(get_db), redis_conn: aioredis.Redis = Depends(get_redis)):
    ctx = await _authorize_session(request, db, redis_conn, sid, "subtitles")
    return await _library_response(db, ctx["video"].id, subtitle_id, names=body.names)


@router.get("/s/{sid}/subtitles/{subtitle_id}/library-fonts/{digest}")
async def session_library_font(sid: str, subtitle_id: uuid.UUID, digest: str, request: Request,
                               db: AsyncSession = Depends(get_db), redis_conn: aioredis.Redis = Depends(get_redis)):
    ctx = await _authorize_session(request, db, redis_conn, sid, "subtitles")
    return await _library_response(db, ctx["video"].id, subtitle_id, digest=digest)


async def _legacy_library_video(token_or_video_id, request, token, db, redis_conn):
    try:
        expected = uuid.UUID(token_or_video_id)
        actual = token or request.headers.get("X-Playback-Token") or request.query_params.get("token")
    except ValueError:
        expected, actual = None, token_or_video_id
    if not actual:
        raise HTTPException(status_code=401, detail="Playback token required")
    data = await verify_playback_token(db, redis_conn, actual)
    if not data or (expected and data["video"].id != expected):
        raise HTTPException(status_code=404, detail="Media not found")
    await _enforce_legacy_geo(request, db, redis_conn, data)
    return data["video"]


@router.post("/{token_or_video_id}/subtitles/{subtitle_id}/library-fonts")
async def legacy_library_fonts(token_or_video_id: str, subtitle_id: uuid.UUID, request: Request,
                               body: FontLookup, token: Optional[str] = None,
                               db: AsyncSession = Depends(get_db), redis_conn: aioredis.Redis = Depends(get_redis)):
    video = await _legacy_library_video(token_or_video_id, request, token, db, redis_conn)
    return await _library_response(db, video.id, subtitle_id, names=body.names)


@router.get("/{token_or_video_id}/subtitles/{subtitle_id}/library-fonts/{digest}")
async def legacy_library_font(token_or_video_id: str, subtitle_id: uuid.UUID, digest: str, request: Request,
                              token: Optional[str] = None, db: AsyncSession = Depends(get_db),
                              redis_conn: aioredis.Redis = Depends(get_redis)):
    video = await _legacy_library_video(token_or_video_id, request, token, db, redis_conn)
    return await _library_response(db, video.id, subtitle_id, digest=digest)


@router.get("/s/{sid}/{subpath:path}")
async def session_serve_media(
    sid: str,
    subpath: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Session-authorized media catch-all: variants, segments, VTT, poster."""
    ctx = await _authorize_session(request, db, redis_conn, sid, subpath)
    await _enforce_quality(ctx, subpath, sid, db)
    if (ctx["session"].get("authorization_type") != "admin"
            and Path(subpath).suffix.lower() in {".ts", ".m4s", ".cmfv"}):
        from app.security.segment_pacing import enforce_segment_pacing
        await enforce_segment_pacing(db, redis_conn, sid)

    if subpath.endswith(".m3u8") and "/" in subpath:
        resolved, internal = await _resolve_generation_asset(ctx, subpath, db)
        return _variant_playlist_response(ctx, sid, subpath, resolved)
    transfer_policy = (ctx.get("authz_snapshot") or {}).get("transfer_policy")
    if transfer_policy is None:
        # Compatibility for legacy contexts only. Session routes read this
        # non-authoritative delivery setting in the media metadata query.
        from app.api.v1.admin_transfer_settings import get_transfer_policy
        transfer_policy = await get_transfer_policy(db)
        if hasattr(db, "in_transaction") and db.in_transaction():
            await db.commit()
    if not transfer_policy["playback_kbps"]:
        from app.services.object_storage import cdn_redirect
        try:
            cdn_url = await cdn_redirect(db, ctx["video"].id, uuid.UUID(ctx["session"]["generation_id"]), subpath)
        except ValueError:
            raise HTTPException(403, "Invalid asset path")
        if cdn_url:
            return RedirectResponse(cdn_url, status_code=307, headers={"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"})
    resolved, internal = await _resolve_generation_asset(ctx, subpath, db)
    return _media_file_response(ctx["video"], resolved, internal, sid, subpath,
                                playback_kbps=transfer_policy["playback_kbps"])


# ---------------------------------------------------------------------------
# Legacy opaque-token routes (transition window only). New watch pages use the
# session routes above; these remain so pre-deploy pages survive until their
# 30-minute token TTL expires.
# ---------------------------------------------------------------------------

@router.get("/{token}/master.m3u8")
async def get_master_playlist(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Dynamically serve authorized HLS master playlist with soft subtitle integration."""
    token_data = await verify_playback_token(db, redis_conn, token)
    if not token_data:
        logger.warning("Unauthorized master playlist request (invalid or expired token)")
        raise HTTPException(status_code=404, detail="Media not found or expired")
    await _enforce_legacy_geo(request, db, redis_conn, token_data)

    video: Video = token_data["video"]
    from app.services.series_quality import disabled_for_video
    global_allowed = await _viewer_quality_policy(db) - await disabled_for_video(db, video)
    global_denied = {quality_rank(q) for q in {"360p", "480p", "720p", "1080p", "1440p", "2160p"} - global_allowed}
    legacy_plan = str(token_data.get("plan", "")).lower()
    legacy_vip_allowed = token_data.get("authorization_type") == "admin" or legacy_plan in {"vip", "owner", "admin", "platform_admin"}
    ready_heights = set((await db.scalars(select(VideoRendition.resolution_height).where(
        VideoRendition.video_id == video.id, VideoRendition.is_ready.is_(True)))).all())
    content = await _build_master_playlist(
        db, video, token_data["active_generation_id"], allow_vip_renditions=legacy_vip_allowed,
        allowed_ranks={int(h) for h in ready_heights if h},
    )
    content = _filter_master_variants(content, None, {rank for rank in global_denied if rank is not None})
    return Response(
        content=content,
        media_type=_M3U8,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )



@router.get("/{token}/subtitles/{sub_id}/index.m3u8")
async def get_subtitle_media_playlist(
    token: str,
    sub_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Serve dynamic HLS WebVTT subtitle playlist."""
    token_data = await verify_playback_token(db, redis_conn, token)
    if not token_data:
        raise HTTPException(status_code=404, detail="Media not found or expired")
    await _enforce_legacy_geo(request, db, redis_conn, token_data)

    video: Video = token_data["video"]
    stmt = select(VideoSubtitle).where(
        and_(
            VideoSubtitle.id == sub_id,
            VideoSubtitle.video_id == video.id,
            VideoSubtitle.is_playable == True,
            VideoSubtitle.webvtt_path.is_not(None),
        )
    )
    result = await db.execute(stmt)
    sub = result.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subtitle not found")

    duration = float(video.source_duration_seconds or 10.0)
    playlist_content = SubtitleService.generate_hls_subtitle_playlist(
        duration_seconds=duration,
        vtt_filename=f"../{sub.id}.vtt",
    )
    return Response(
        content=playlist_content,
        media_type=_M3U8,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@router.get("/{token_or_video_id}/subtitles/{subtitle_id}/file")
async def get_subtitle_file(
    token_or_video_id: str,
    subtitle_id: uuid.UUID,
    request: Request,
    token: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """
    Serve authorized raw subtitle file (ASS/SSA or VTT).
    Accepts token as first path param, or video_id as path param with ?token=... query/header.
    """
    actual_token = token
    expected_video_id = None
    try:
        expected_video_id = uuid.UUID(token_or_video_id)
        if not actual_token:
            actual_token = request.headers.get("X-Playback-Token") or request.query_params.get("token")
    except ValueError:
        actual_token = token_or_video_id

    if not actual_token:
        raise HTTPException(status_code=401, detail="Playback token required")

    token_data = await verify_playback_token(db, redis_conn, actual_token)
    if not token_data:
        raise HTTPException(status_code=404, detail="Media not found or expired")
    await _enforce_legacy_geo(request, db, redis_conn, token_data)

    video: Video = token_data["video"]
    if expected_video_id and video.id != expected_video_id:
        raise HTTPException(status_code=403, detail="Token mismatch for video")

    return await _serve_subtitle_file(db, video, subtitle_id)


@router.get("/{token_or_video_id}/fonts/{font_asset_id}")
async def get_font_asset(
    token_or_video_id: str,
    font_asset_id: uuid.UUID,
    request: Request,
    token: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """
    Serve authorized font binary asset for true ASS subtitle rendering.
    Accepts token as first path param, or video_id as path param with ?token=... query/header.
    Opaque asset ID is resolved from database - arbitrary filesystem traversal is rejected.
    """
    actual_token = token
    expected_video_id = None
    try:
        expected_video_id = uuid.UUID(token_or_video_id)
        if not actual_token:
            actual_token = request.headers.get("X-Playback-Token") or request.query_params.get("token")
    except ValueError:
        actual_token = token_or_video_id

    if not actual_token:
        raise HTTPException(status_code=401, detail="Playback token required")

    token_data = await verify_playback_token(db, redis_conn, actual_token)
    if not token_data:
        raise HTTPException(status_code=404, detail="Media not found or expired")
    await _enforce_legacy_geo(request, db, redis_conn, token_data)

    video: Video = token_data["video"]
    if expected_video_id and video.id != expected_video_id:
        raise HTTPException(status_code=403, detail="Token mismatch for video")

    return await _serve_font_asset(db, video, font_asset_id, token_data["active_generation_id"])


@router.get("/{token}/{subpath:path}")
async def serve_protected_media(
    token: str,
    subpath: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Authorize and deliver protected media assets via Nginx X-Accel-Redirect."""
    token_data = await verify_playback_token(db, redis_conn, token)
    if not token_data:
        raise HTTPException(status_code=404, detail="Media not found or expired")

    await _enforce_legacy_geo(request, db, redis_conn, token_data)
    video: Video = token_data["video"]
    active_gen_id = token_data["active_generation_id"]
    requested_quality = (subpath or "").split("/", 1)[0]
    from app.services.series_quality import disabled_for_video
    global_allowed = await _viewer_quality_policy(db) - await disabled_for_video(db, video)
    requested_rank = quality_rank(requested_quality)
    if requested_rank is not None and f"{requested_rank}p" not in global_allowed:
        raise HTTPException(status_code=403, detail="This quality is disabled by platform policy")
    rendition = await db.scalar(select(VideoRendition).where(
        VideoRendition.video_id == video.id,
        VideoRendition.quality_label == requested_quality,
        VideoRendition.is_ready.is_(True),
    ))
    legacy_plan = str(token_data.get("plan", "")).lower()
    legacy_vip_allowed = token_data.get("authorization_type") == "admin" or legacy_plan in {"vip", "owner", "admin", "platform_admin"}
    if requested_rank is not None and rendition is None:
        raise HTTPException(status_code=404, detail="Rendition unavailable")
    if rendition and rendition.is_vip_only and not legacy_vip_allowed:
        raise HTTPException(status_code=403, detail="VIP entitlement required for this rendition")

    class _LegacyCtx(dict):
        pass

    ctx = _LegacyCtx()
    ctx["video"] = video
    ctx["session"] = {"generation_id": str(active_gen_id)}
    resolved, internal = await _resolve_generation_asset(ctx, subpath, db)
    from app.api.v1.admin_transfer_settings import get_transfer_policy
    transfer_policy = await get_transfer_policy(db)
    return _media_file_response(video, resolved, internal,
                                playback_kbps=transfer_policy["playback_kbps"])



@router.post("/{token}/event")
async def track_playback_event(
    token: str,
    body: PlaybackEventRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn: aioredis.Redis = Depends(get_redis),
):
    """Privacy-conscious viewer playback analytics tracking."""
    token_data = await verify_playback_token(db, redis_conn, token)
    if not token_data:
        raise HTTPException(status_code=404, detail="Session expired")
    await _enforce_legacy_geo(request, db, redis_conn, token_data)

    video: Video = token_data["video"]
    viewer_session_id = token_data.get("viewer_session_id") or "anon"
    return await _track_event(db, request, video, body, f"{viewer_session_id}_{video.id}", redis_conn)


def _plan_can_access_vip_renditions(principal: dict) -> bool:
    return str((principal or {}).get("plan", "")).lower() in {
        "vip", "owner", "admin", "platform_admin",
    }

