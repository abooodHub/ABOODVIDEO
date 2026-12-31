"""Minimal public embed surface, separate from catalog and admin routes."""
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from urllib.parse import urlparse
import re
import uuid
import base64
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qs, urlsplit

from app.api.watch_routes import (
    VIEWER_COOKIE_NAME,
    _init_playback_session,
    get_authenticated_admin,
    get_authenticated_playback_user,
    get_library_meta,
    get_watch_subtitles,
    render_not_found_page,
    render_watch_template,
    direct_mp4_playback_url,
    render_unauthorized_domain_page,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.models.video import Video, VideoStatus, VideoVisibility
from app.models.subscription import ExternalIdentityLink
from app.models.user import User
from app.security.playback_token import ViewerSessionManager
from app.api.wp_private_media import _key as _wp_private_media_key

from app.services.embed_settings import get_all_embed_settings, build_frame_ancestors, is_embed_host_allowed

router = APIRouter(include_in_schema=False)

_WP_EMBED_DOMAIN = b"okdonghua/player-embed/v1."


def _approved_parent_origin(value: str, allowed_domains: list[str]) -> bool:
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username or parsed.password or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment):
            return False
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            return False
        return is_embed_host_allowed(parsed.hostname.lower(), allowed_domains)
    except (TypeError, ValueError):
        return False


def _valid_wp_player_post_origin(
    request_origin: str, platform_origin: str, parent_origin: str, allowed_domains: list[str],
    fetch_dest: str = "", fetch_mode: str = "", fetch_site: str = "",
) -> bool:
    same_origin = request_origin == platform_origin
    opaque_form = (
        request_origin == "null" and fetch_dest.lower() == "iframe"
        and fetch_mode.lower() == "navigate" and fetch_site.lower() == "same-origin"
    )
    return (
        (same_origin or opaque_form)
        and _approved_parent_origin(parent_origin, allowed_domains)
    )


def _verify_wp_player_ticket(ticket: str) -> dict:
    if not isinstance(ticket, str) or len(ticket) > 4096:
        raise HTTPException(401, "Invalid WordPress player ticket")
    try:
        encoded, signature = ticket.split(".", 1)
        raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        claims = json.loads(raw)
        canonical = json.dumps(claims, separators=(",", ":"), ensure_ascii=False)
        canonical_encoded = base64.urlsafe_b64encode(canonical.encode()).decode().rstrip("=")
        if canonical_encoded != encoded:
            raise ValueError("noncanonical")
        if not isinstance(claims, dict) or list(claims) != ["v", "kid", "iss", "sub", "vid", "ep", "origin", "iat", "exp", "jti"]:
            raise ValueError("claims")
        key = _wp_private_media_key(claims["kid"])
        expected = hmac.new(key, _WP_EMBED_DOMAIN + encoded.encode(), hashlib.sha256).hexdigest()
        now = int(time.time())
        if (not hmac.compare_digest(expected, signature) or claims["v"] != 1
                or claims["iss"] != settings.EXTERNAL_IDENTITY_ISSUER
                or not isinstance(claims["sub"], str) or not claims["sub"].isdigit()
                or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", claims["vid"])
                or type(claims["ep"]) is not int or claims["ep"] < 1
                or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                or claims["iat"] > now + 10 or claims["exp"] <= now
                or claims["exp"] - claims["iat"] > 45
                or not re.fullmatch(r"[a-f0-9]{32}", claims["jti"])
                or not isinstance(claims["origin"], str)):
            raise ValueError("invalid")
        return claims
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "Invalid WordPress player ticket") from exc


@router.get("/embed/wp-bootstrap", response_class=HTMLResponse)
async def wordpress_embed_bootstrap(request: Request, db: AsyncSession = Depends(get_db)):
    """Small, non-secret bootstrap document; the signed ticket is POSTed in the iframe."""
    cfg = await get_all_embed_settings(db)
    allowed = cfg.get("allowed_domains", ["localhost", "127.0.0.1"])
    parent_origin = request.query_params.get("origin", "")
    if not _approved_parent_origin(parent_origin, allowed):
        return render_unauthorized_domain_page("غير معروف")
    request.state.embed_frame_ancestors = build_frame_ancestors(allowed)
    try:
        video_id = str(uuid.UUID(request.query_params.get("video", "")))
        episode_id = int(request.query_params.get("episode", "0"))
        if episode_id < 1:
            raise ValueError
    except (ValueError, TypeError):
        return render_not_found_page(embed_mode=True)
    from html import escape
    body = (
        '<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">'
        '<meta name="referrer" content="no-referrer"><title>ABOODVIDEO</title>'
        '<body><p>جارٍ تهيئة المشغل…</p><div id="abv-wp-bootstrap" data-parent-origin="'
        + escape(parent_origin, quote=True) + '" data-video="' + escape(video_id, quote=True)
        + '" data-episode="' + str(episode_id) + '"></div>'
        '<script src="/static/js/wp_embed_bootstrap.js" defer></script></body></html>'
    )
    return HTMLResponse(body, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/embed/wp-session", response_class=HTMLResponse)
async def wordpress_embed_session(request: Request, db: AsyncSession = Depends(get_db), redis_conn=Depends(get_redis)):
    """Consume a one-use WP assertion and render the existing protected ABOODVIDEO player."""
    try:
        form = parse_qs((await request.body()).decode("utf-8"), strict_parsing=True)
        ticket = form.get("assertion", [""])[0]
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(400, "Malformed player launch request")
    claims = _verify_wp_player_ticket(ticket)
    cfg = await get_all_embed_settings(db)
    allowed = cfg.get("allowed_domains", ["localhost", "127.0.0.1"])
    request_origin = request.headers.get("origin", "")
    platform_origin = f"{request.url.scheme}://{request.url.netloc}"
    parent_origin = claims["origin"]
    # The POST is initiated inside the platform iframe. Its Origin is the
    # platform itself; the short-lived signed ticket binds the WordPress parent.
    # Never trust a caller-supplied parent origin.
    if not _valid_wp_player_post_origin(
        request_origin, platform_origin, parent_origin, allowed,
        request.headers.get("sec-fetch-dest", ""),
        request.headers.get("sec-fetch-mode", ""),
        request.headers.get("sec-fetch-site", ""),
    ):
        raise HTTPException(403, "Embed origin denied")
    origin = parent_origin

    video = await db.scalar(select(Video).options(selectinload(Video.renditions)).where(Video.id == uuid.UUID(claims["vid"])))
    if (not video or video.trashed_at is not None or video.status != VideoStatus.READY
            or not video.active_generation_id or video.visibility != VideoVisibility.PRIVATE
            or video.share_revoked):
        return render_not_found_page(embed_mode=True)
    link = await db.scalar(select(ExternalIdentityLink).where(
        ExternalIdentityLink.provider == claims["iss"],
        ExternalIdentityLink.external_subject == claims["sub"],
    ))
    user = await db.scalar(select(User).where(User.id == link.user_id, User.is_active.is_(True))) if link else None
    if not user:
        raise HTTPException(403, "Linked WordPress identity unavailable")
    try:
        accepted = await redis_conn.set(f"abv:wp-player-ticket:{claims['jti']}", "1", nx=True,
                                        ex=max(1, claims["exp"] - int(time.time())))
    except Exception as exc:
        raise HTTPException(503, "Player launch verification unavailable") from exc
    if not accepted:
        raise HTTPException(409, "Player launch ticket already used")

    request.state.embed_frame_ancestors = build_frame_ancestors(allowed)
    token, cookie_header = await _init_playback_session(
        request=request, db=db, redis_conn=redis_conn, video=video, admin_user=None,
        playback_user=user, share_id=video.share_id, authorization_type="wordpress",
        external_identity_provider=claims["iss"], external_identity_subject=claims["sub"],
    )
    subtitles = await get_watch_subtitles(db, video.id)
    is_4k = any(r.quality_label in ("2160p", "4K") or (r.resolution_height and r.resolution_height >= 2160) for r in (video.renditions or []))
    has_ass = any((s.get("format") or "").lower() in ("ass", "ssa") or s.get("renderer") == "libass" for s in subtitles)
    return render_watch_template(
        title=video.title, share_id=video.share_id or str(video.id), playback_token=token,
        direct_media_url=direct_mp4_playback_url(video, token), cookie_header=cookie_header,
        playback_jwt_cookie_header=getattr(request.state, "playback_jwt_cookie", None),
        playback_policy=getattr(request.state, "playback_policy", {}),
        poster_url=f"/api/v1/playback/{token}/poster.webp" if video.poster_path else "",
        subtitles=subtitles, library_meta=get_library_meta(video), series_name=video.series_name,
        season_number=video.season_number, episode_number=video.episode_number,
        description=video.description, is_4k=is_4k, has_ass=has_ass, embed_mode=True,
        primary_color=cfg.get("default_color"), watermark_text=getattr(request.state, "viewer_watermark", None) or cfg.get("default_watermark", "ABOODVIDEO"),
        skip_intro_seconds=cfg.get("default_skip_intro", 85), skip_outro_seconds=cfg.get("default_skip_outro", 0), embed_parent_origin=origin,
    )


@router.get("/embed/{share_id}")
async def embed_video_page(
    share_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis_conn=Depends(get_redis),
):
    """Render the existing player without catalog, episode, or admin chrome, with hotlink protection and customizations."""
    # ─── 0. Load Embed & CDN Settings (cached) ───
    embed_cfg = await get_all_embed_settings(db)
    allowed_domains = embed_cfg.get("allowed_domains", ["localhost", "127.0.0.1"])

    request.state.embed_frame_ancestors = build_frame_ancestors(allowed_domains)

    # ─── 1. Domain Whitelisting & Hotlink Protection ───
    referer = request.headers.get("Referer", "")
    origin = request.headers.get("Origin", "")
    fetch_destination = request.headers.get("Sec-Fetch-Dest", "").lower()
    embed_only = bool(embed_cfg.get("embed_only_mode"))

    # Browser-provided fetch metadata distinguishes an iframe from a direct
    # top-level navigation. Fail closed when embed-only mode is enabled.
    if embed_only and fetch_destination not in {"iframe", "object", "embed"}:
        return render_unauthorized_domain_page("الوصول المباشر")

    # parent_domain is caller-controlled query data and cannot establish the
    # embedding site's identity. A missing/invalid browser origin is denied.
    check_target = referer or origin
    if embed_only and not check_target:
        return render_unauthorized_domain_page("غير معروف")
    if check_target:
        try:
            parsed = urlparse(check_target)
            host = (parsed.hostname or "").lower()
            if not host:
                return render_unauthorized_domain_page("غير معروف")
            is_allowed = is_embed_host_allowed(host, allowed_domains)
            if not is_allowed:
                return render_unauthorized_domain_page(domain=host)
        except (TypeError, ValueError):
            return render_unauthorized_domain_page("غير معروف")

    # ─── 2. Query Parameters Customization (with DB fallbacks) ───
    # Color (hex format: 00d2be or #00d2be)
    raw_color = request.query_params.get("color", "").strip()
    primary_color = embed_cfg.get("default_color", "#00d2be")
    if raw_color:
        clean_hex = raw_color.lstrip("#")
        if re.fullmatch(r"[0-9a-fA-F]{3}|[0-9a-fA-F]{6}", clean_hex):
            primary_color = f"#{clean_hex}"

    # Custom Watermark text
    raw_watermark = request.query_params.get("watermark", "").strip()
    watermark_text = raw_watermark[:40] if raw_watermark else embed_cfg.get("default_watermark", "ABOODVIDEO")

    # Skip intro seconds (0 disables button)
    skip_str = request.query_params.get("skip", "").strip()
    skip_intro_seconds = embed_cfg.get("default_skip_intro", 85)
    if skip_str.isdigit():
        skip_intro_seconds = int(skip_str)

    # Autoplay
    auto_play = request.query_params.get("autoplay") in ("1", "true")

    # Start time
    t_str = request.query_params.get("t", "").strip()
    start_time = None
    try:
        if t_str:
            start_time = float(t_str)
    except ValueError:
        pass

    # Pause Banner
    banner_flag = request.query_params.get("banner", "")
    pause_banner = None
    default_banner = embed_cfg.get("pause_banner", {})
    if banner_flag in ("1", "true") or (not banner_flag and default_banner.get("enabled")):
        pause_banner = {
            "title": request.query_params.get("banner_title") or default_banner.get("title", "تابعنا على قنواتنا الرسمية"),
            "text": request.query_params.get("banner_text") or default_banner.get("text", "انضم إلينا لمتابعة جميع الحلقات والإصدارات الجديدة بجودة 4K"),
            "link": request.query_params.get("banner_link") or default_banner.get("link", ""),
        }

    # ─── 3. Video Access Validation ───
    parsed_uuid = None
    try:
        parsed_uuid = uuid.UUID(share_id)
    except (ValueError, AttributeError):
        pass

    if parsed_uuid:
        stmt = (
            select(Video)
            .options(selectinload(Video.renditions))
            .where(Video.id == parsed_uuid)
        )
    else:
        stmt = (
            select(Video)
            .options(selectinload(Video.renditions))
            .where(Video.share_id == share_id)
        )
    video = (await db.execute(stmt)).scalar_one_or_none()

    unavailable = lambda: render_not_found_page(embed_mode=True)
    if not video or video.trashed_at is not None:
        return unavailable()
    if video.status != VideoStatus.READY or not video.active_generation_id:
        return unavailable()

    admin_user = await get_authenticated_admin(request, db, video)
    playback_user = await get_authenticated_playback_user(request, db)
    if video.visibility == VideoVisibility.PRIVATE and not admin_user:
        return unavailable()
    if video.share_revoked:
        return unavailable()

    effective_share_id = video.share_id or share_id

    viewer_session_id = request.cookies.get(VIEWER_COOKIE_NAME)
    password_required = False
    if video.visibility == VideoVisibility.PASSWORD_PROTECTED:
        password_required = not await ViewerSessionManager.has_password_access(
            redis_conn, viewer_session_id, video.id
        )
        if password_required:
            return render_watch_template(
                title=video.title,
                share_id=effective_share_id,
                is_password_required=True,
                embed_mode=True,
                primary_color=primary_color,
                watermark_text=getattr(request.state, "viewer_watermark", None) or watermark_text,
                skip_intro_seconds=skip_intro_seconds,
                skip_outro_seconds=embed_cfg.get("default_skip_outro", 0),
                auto_play=auto_play,
                start_time=start_time,
                pause_banner=pause_banner,
            )

    token, cookie_header = await _init_playback_session(
        request=request,
        db=db,
        redis_conn=redis_conn,
        video=video,
        admin_user=admin_user,
        playback_user=playback_user,
        share_id=effective_share_id,
        viewer_session_id=viewer_session_id,
    )
    subtitles = await get_watch_subtitles(db, video.id)
    is_4k = any(
        r.quality_label in ("2160p", "4K") or (r.resolution_height and r.resolution_height >= 2160)
        for r in (video.renditions or [])
    )
    has_ass = any(
        (s.get("format") or "").lower() in ("ass", "ssa") or s.get("renderer") == "libass"
        for s in subtitles
    )
    return render_watch_template(
        title=video.title,
        share_id=effective_share_id,
        playback_token=token,
        direct_media_url=direct_mp4_playback_url(video, token),
        cookie_header=cookie_header,
        playback_jwt_cookie_header=getattr(request.state, "playback_jwt_cookie", None),
        playback_policy=getattr(request.state, "playback_policy", {}),
        poster_url=f"/api/v1/playback/{token}/poster.webp" if video.poster_path else "",
        subtitles=subtitles,
        library_meta=get_library_meta(video),
        series_name=video.series_name,
        season_number=video.season_number,
        episode_number=video.episode_number,
        description=video.description,
        is_4k=is_4k,
        has_ass=has_ass,
        embed_mode=True,
        primary_color=primary_color,
        watermark_text=getattr(request.state, "viewer_watermark", None) or watermark_text,
        skip_intro_seconds=skip_intro_seconds,
        skip_outro_seconds=embed_cfg.get("default_skip_outro", 0),
        auto_play=auto_play,
        start_time=start_time,
        pause_banner=pause_banner,
    )
