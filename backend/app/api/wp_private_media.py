import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.config import settings
from app.core.database import get_db
from app.models.video import Video, VideoRendition, VideoStatus, VideoVisibility
from app.models.subscription import ExternalIdentityLink
from app.models.user import User

router = APIRouter(tags=["WordPress private media bridge"])
TOKEN_DOMAIN = b"okdonghua/private-media/v1."
KEY_DOMAIN = b"okdonghua/private-media/signing-key/v1"
SAFE_PART = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*$")


def _key(kid: str) -> bytes:
    ring_json = os.getenv("WP_PRIVATE_MEDIA_HMAC_KEYS_JSON", "")
    if ring_json:
        try:
            ring = json.loads(ring_json)
        except (TypeError, json.JSONDecodeError):
            raise HTTPException(503, "Private delivery unavailable")
        if not isinstance(ring, dict):
            raise HTTPException(503, "Private delivery unavailable")
        entry = ring.get(kid)
        if not isinstance(entry, dict) or entry.get("revoked") is True:
            raise HTTPException(404, "Media unavailable")
        until = entry.get("valid_until")
        if until is not None and (type(until) is not int or int(time.time()) >= until):
            raise HTTPException(404, "Media unavailable")
        raw = entry.get("key", "")
    else:
        if kid != os.getenv("WP_PRIVATE_MEDIA_KEY_ID"):
            raise HTTPException(404, "Media unavailable")
        raw = os.getenv("WP_PRIVATE_MEDIA_HMAC_KEY", "")
    if not isinstance(raw, str) or not re.fullmatch(r"[a-fA-F0-9]{64,128}", raw):
        raise HTTPException(503, "Private delivery unavailable")
    return bytes.fromhex(raw)


def _verify(token: str, resource: str) -> dict:
    if len(token) > 2048 or not SAFE_PART.fullmatch(resource.split("/")[-1] or ""):
        raise HTTPException(404, "Media unavailable")
    m = re.fullmatch(r"([A-Za-z0-9_-]+)\.([a-f0-9]{64})", token)
    if not m:
        raise HTTPException(404, "Media unavailable")
    payload = m.group(1)
    try:
        padded = payload + "=" * (-len(payload) % 4)
        raw = base64.urlsafe_b64decode(padded.encode())
        claims = json.loads(raw)
    except Exception:
        raise HTTPException(404, "Media unavailable")
    expected_fields = ["v", "kid", "ep", "sid", "res", "scope", "sub", "iss", "ext", "iat", "exp"]
    if not isinstance(claims, dict) or list(claims) != expected_fields:
        raise HTTPException(404, "Media unavailable")
    canonical = json.dumps(claims, separators=(",", ":"), ensure_ascii=False)
    canonical_payload = base64.urlsafe_b64encode(canonical.encode()).decode().rstrip("=")
    now = int(time.time())
    kid = claims.get("kid")
    if canonical_payload != payload or claims.get("v") != 2 or not isinstance(kid, str) or not re.fullmatch(r"[a-z0-9_-]{1,32}", kid):
        raise HTTPException(404, "Media unavailable")
    key = _key(kid)
    expected = hmac.new(key, TOKEN_DOMAIN + payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, m.group(2)):
        raise HTTPException(404, "Media unavailable")
    if not all(isinstance(claims.get(k), int) for k in ("ep", "iat", "exp")) or claims["iat"] < 1 or claims["exp"] <= claims["iat"] or claims["exp"] - claims["iat"] > 300 or claims["iat"] > now + 15 or now >= claims["exp"]:
        raise HTTPException(404, "Media unavailable")
    if not re.fullmatch(r"[a-f0-9]{32}", str(claims.get("sid", ""))) or not re.fullmatch(r"[a-f0-9]{64}", str(claims.get("sub", ""))):
        raise HTTPException(404, "Media unavailable")
    if (not isinstance(claims.get("iss"), str) or claims.get("iss") != settings.EXTERNAL_IDENTITY_ISSUER
            or not isinstance(claims.get("ext"), str) or not claims["ext"].strip()
            or len(claims["ext"]) > 256):
        raise HTTPException(404, "Media unavailable")
    if not isinstance(claims.get("res"), str) or not claims["res"].startswith(f'e{claims["ep"]}/{claims["sid"]}/') or claims.get("scope") not in ("file", "package"):
        raise HTTPException(404, "Media unavailable")
    parts = resource.split("/")
    if len(parts) < 4 or parts[0] != f'e{claims["ep"]}' or parts[1] != claims["sid"] or not re.fullmatch(r"[0-9a-fA-F-]{36}", parts[2]) or any(p in (".", "..") or not SAFE_PART.fullmatch(p) for p in parts):
        raise HTTPException(404, "Media unavailable")
    package_root = claims["res"].rsplit("/", 1)[0]
    if claims["scope"] == "file" and resource != claims["res"] or claims["scope"] == "package" and not (resource == claims["res"] or resource.startswith(package_root + "/")):
        raise HTTPException(404, "Media unavailable")
    return claims


def _cors_headers(request: Request) -> dict:
    origin = os.getenv("WP_PRIVATE_MEDIA_ALLOWED_ORIGIN", "")
    headers = {"Cache-Control": "private, no-store, max-age=0", "Pragma": "no-cache", "Vary": "Origin", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS", "Access-Control-Allow-Headers": "Range, Content-Type", "Access-Control-Expose-Headers": "Accept-Ranges, Content-Range, Content-Length", "Access-Control-Max-Age": "0"}
    if request.headers.get("origin") == origin:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
    headers["Vary"] = "Origin, Cookie"
    return headers


def _rendition_relative_path(video_id: uuid.UUID, generation_id: uuid.UUID, playlist_path: str) -> str | None:
    prefix = f"videos/{video_id}/generations/{generation_id}/"
    normalized = playlist_path.replace("\\", "/")
    return normalized[len(prefix):] if normalized.startswith(prefix) else None


def _allowed_rendition_path(rel: str, renditions: list, entitlement,
                            video_id: uuid.UUID, generation_id: uuid.UUID) -> bool:
    from app.security.playback_session import quality_rank
    normalized = rel.replace("\\", "/").lstrip("/")
    for rendition in renditions:
        path = _rendition_relative_path(video_id, generation_id, rendition.playlist_path or "")
        if not path:
            continue
        root = path.rsplit("/", 1)[0]
        if root in ("", "."):
            root = path
        if normalized != root and not normalized.startswith(root.rstrip("/") + "/"):
            continue
        rank = quality_rank(rendition.quality_label) or int(rendition.resolution_height or 0)
        allowed_ranks = {quality_rank(label) for label in entitlement.allowed_qualities}
        codec = (rendition.video_codec or "").lower()
        if any(alias in codec for alias in ("h264", "avc", "avc1", "avc3")):
            codec_ok = "h264" in entitlement.allowed_codecs
        elif any(alias in codec for alias in ("h265", "hevc", "hvc1", "hev1", "x265")):
            codec_ok = "h265" in entitlement.allowed_codecs
        else:
            codec_ok = not codec
        # The per-rendition VIP flag is an independent restriction; a broad
        # quality list on FREE must not make a VIP-only file directly readable.
        if getattr(rendition, "is_vip_only", False) and entitlement.plan == "FREE":
            return False
        return bool(rank and rank in allowed_ranks and codec_ok)
    return False


@router.api_route("/private-media/{token}/{resource:path}", methods=["GET", "HEAD", "OPTIONS"], include_in_schema=False)
async def wordpress_private_media(token: str, resource: str, request: Request, db: AsyncSession = Depends(get_db)):
    # Every object and Range validates both the signed resource and login-session proof.
    claims = _verify(token, resource)
    origin = os.getenv("WP_PRIVATE_MEDIA_ALLOWED_ORIGIN", "")
    if request.headers.get("origin") not in (None, origin):
        raise HTTPException(403, "Origin denied")
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=_cors_headers(request))
    credential = request.cookies.get("abv_media_session", "")
    if not re.fullmatch(r"[a-f0-9]{64}", credential):
        raise HTTPException(404, "Media unavailable")
    subject = hmac.new(_key(claims["kid"]), ("session|" + credential).encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(subject, claims["sub"]):
        raise HTTPException(404, "Media unavailable")
    link = await db.scalar(select(ExternalIdentityLink).where(
        ExternalIdentityLink.provider == claims["iss"],
        ExternalIdentityLink.external_subject == claims["ext"],
    ))
    user = await db.scalar(select(User).where(User.id == link.user_id, User.is_active.is_(True))) if link else None
    if not user:
        raise HTTPException(404, "Media unavailable")
    from app.services.entitlements import playback_entitlement_for_user_db
    entitlement = await playback_entitlement_for_user_db(db, user)
    parts = resource.split("/")
    try:
        video_id = uuid.UUID(parts[2])
    except ValueError:
        raise HTTPException(404, "Media unavailable")
    video = await db.scalar(select(Video).where(Video.id == video_id))
    if not video or video.status != VideoStatus.READY or video.visibility != VideoVisibility.PRIVATE or not video.active_generation_id:
        raise HTTPException(404, "Media unavailable")
    from dataclasses import replace
    from app.services.series_quality import disabled_for_video
    disabled = await disabled_for_video(db, video)
    entitlement = replace(entitlement, allowed_qualities=tuple(
        q for q in entitlement.allowed_qualities if q not in disabled))
    rendition_rows = (await db.scalars(select(VideoRendition).where(
        VideoRendition.video_id == video.id,
        VideoRendition.is_ready.is_(True),
    ))).all()
    base = Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / "generations" / str(video.active_generation_id)
    rel = "/".join(parts[3:])
    if rel == "key":
        from app.services import hls_crypto
        generation_key = hls_crypto.get_generation_key(video.id, video.active_generation_id)
        if not generation_key:
            raise HTTPException(404, "Media unavailable")
        headers = _cors_headers(request)
        headers["Content-Type"] = "application/octet-stream"
        headers["X-Content-Type-Options"] = "nosniff"
        return Response(content=generation_key, media_type="application/octet-stream", headers=headers)
    resolved = (base / rel).resolve()
    if not resolved.is_relative_to(base.resolve()) or not resolved.is_file():
        raise HTTPException(404, "Media unavailable")
    # Subtitle HLS playlists are package assets, not video renditions. They are
    # reachable only inside a signed package and only while the viewer has at
    # least one currently allowed rendition for this video.
    is_subtitle_playlist = (
        resolved.suffix.lower() == ".m3u8"
        and len(Path(rel).parts) >= 2
        and Path(rel).parts[0].lower() == "subtitles"
    )
    if rel != "master.m3u8" and not _allowed_rendition_path(
        rel, rendition_rows, entitlement, video.id, video.active_generation_id,
    ):
        # A valid package token must not expose an unauthorized quality by
        # guessing its path. Non-rendition assets require at least one allowed
        # rendition of the current video.
        if not any(_allowed_rendition_path(
            _rendition_relative_path(video.id, video.active_generation_id, r.playlist_path or "") or "",
            [r], entitlement, video.id, video.active_generation_id,
        ) for r in rendition_rows):
            raise HTTPException(404, "Media unavailable")
        if (Path(rel).suffix.lower() not in {".vtt", ".ass", ".ssa", ".ttf", ".otf", ".woff", ".woff2"}
                and rel != "key" and not is_subtitle_playlist):
            raise HTTPException(404, "Media unavailable")
    headers = _cors_headers(request)
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=headers)
    if resolved.suffix.lower() == ".m3u8":
        try:
            text = resolved.read_text(encoding="utf-8")
        except OSError:
            raise HTTPException(404, "Media unavailable")
        parent = "/".join(parts[3:-1])
        base_resource = "/".join(parts[:3])
        def protected(child: str) -> str:
            from urllib.parse import urlsplit
            parsed = urlsplit(child)
            if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or child.startswith("/"):
                raise HTTPException(404, "Media unavailable")
            stack = list(parts[3:-1])
            for item in parsed.path.split("/"):
                if item in ("", "."):
                    continue
                if item == "..":
                    if not stack:
                        raise HTTPException(404, "Media unavailable")
                    stack.pop()
                else:
                    if not SAFE_PART.fullmatch(item):
                        raise HTTPException(404, "Media unavailable")
                    stack.append(item)
            child_resource = base_resource + "/" + "/".join(stack)
            _verify(token, child_resource)
            return "/private-media/" + token + "/" + quote(child_resource, safe="/-_.")
        from app.security.playback_session import quality_rank
        from app.api.v1.playback import _filter_master_variants
        allowed_ranks = {quality_rank(label) for label in entitlement.allowed_qualities if quality_rank(label)}
        allowed_ranks &= {int(r.resolution_height) for r in rendition_rows if r.resolution_height}
        denied_vip = ({int(r.resolution_height) for r in rendition_rows
                       if r.is_vip_only and r.resolution_height}
                      if entitlement.plan == "FREE" else set())
        text = _filter_master_variants(text, None, denied_vip, allowed_ranks,
                                       allowed_codecs=set(entitlement.allowed_codecs))
        out = []
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                out.append(line)
            elif stripped.startswith("#"):
                out.append(re.sub(r'URI="([^"]+)"', lambda m: 'URI="' + protected(m.group(1)) + '"', line))
            else:
                out.append(protected(stripped))
        headers["Content-Type"] = "application/vnd.apple.mpegurl"
        return Response("\n".join(out) + "\n", headers=headers)
    media_type = {".ts": "video/mp2t", ".mp4": "video/mp4", ".m4s": "video/iso.segment", ".vtt": "text/vtt"}.get(resolved.suffix.lower(), "application/octet-stream")
    return FileResponse(resolved, media_type=media_type, headers=headers)
