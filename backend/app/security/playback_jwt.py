"""Short-lived signed playback capabilities (HS256, key-id rotation)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any

from app.core.config import settings

ISSUER = "aboodvideo"
AUDIENCE = "playback"


def playback_jwt_cookie_name(session_id: str) -> str:
    # Cookie names contain only a stable non-secret session fragment; session
    # IDs themselves remain high-entropy and scoped cookies avoid tab clobbering.
    return "av_play_" + hashlib.sha256(session_id.encode()).hexdigest()[:20]


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _keys() -> tuple[str, dict[str, bytes]]:
    """Use externally configured rotating keys; derive a safe legacy key otherwise."""
    raw = os.getenv("PLAYBACK_JWT_KEYS_JSON", "").strip()
    active = os.getenv("PLAYBACK_JWT_ACTIVE_KID", "default").strip() or "default"
    keys: dict[str, bytes] = {}
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                keys = {str(k): str(v).encode("utf-8") for k, v in parsed.items()
                        if str(k) and len(str(v)) >= 32}
        except (TypeError, ValueError):
            keys = {}
    if active not in keys:
        material = hmac.new(settings.SECRET_KEY.encode(), b"aboodvideo:playback-jwt:v1", hashlib.sha256).digest()
        keys.setdefault("default", material)
        active = "default"
    return active, keys


def issue_playback_jwt(*, user_id: str | None, video_id: str, session_id: str,
                       plan: str, allowed_qualities: list[str] | tuple[str, ...],
                       allowed_codecs: list[str] | tuple[str, ...] = ("h264", "h265"),
                       allow_hdr: bool, allow_dolby_vision: bool,
                       policy_version: int, ttl_seconds: int | None = None,
                       now: int | None = None) -> str:
    active, keys = _keys()
    issued = int(time.time() if now is None else now)
    ttl = max(60, min(int(ttl_seconds or settings.PLAYBACK_SESSION_TTL_SECONDS), 3600))
    header = {"alg": "HS256", "typ": "JWT", "kid": active}
    payload = {
        "sub": user_id or "anonymous", "videoId": str(video_id), "sessionId": session_id,
        "tier": plan.lower(), "allowedQualities": list(allowed_qualities),
        "allowedCodecs": list(allowed_codecs),
        "allowHDR": bool(allow_hdr), "allowDolbyVision": bool(allow_dolby_vision),
        "policyVersion": int(policy_version), "iss": ISSUER, "aud": AUDIENCE,
        "iat": issued, "nbf": issued, "exp": issued + ttl, "jti": uuid.uuid4().hex,
    }
    signing_input = f"{_b64(json.dumps(header, separators=(',', ':')).encode())}.{_b64(json.dumps(payload, separators=(',', ':')).encode())}"
    signature = hmac.new(keys[active], signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64(signature)}"


def verify_playback_jwt(token: str, *, video_id: str, session_id: str,
                        now: int | None = None) -> dict[str, Any] | None:
    try:
        head, body, signature = token.split(".")
        header = json.loads(_unb64(head))
        claims = json.loads(_unb64(body))
        if header.get("alg") != "HS256" or header.get("typ") != "JWT":
            return None
        _, keys = _keys()
        key = keys.get(str(header.get("kid", "")))
        if key is None:
            return None
        signing_input = f"{head}.{body}"
        expected = hmac.new(key, signing_input.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(signature)):
            return None
        current = int(time.time() if now is None else now)
        if claims.get("iss") != ISSUER or claims.get("aud") != AUDIENCE:
            return None
        if claims.get("videoId") != str(video_id) or claims.get("sessionId") != session_id:
            return None
        if int(claims.get("nbf", 0)) > current or int(claims.get("exp", 0)) <= current:
            return None
        if (not isinstance(claims.get("allowedQualities"), list)
                or not isinstance(claims.get("allowedCodecs"), list)
                or not claims.get("jti")):
            return None
        return claims
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def build_playback_jwt_cookie(session_id: str, token: str, max_age: int) -> str:
    parts = [f"{playback_jwt_cookie_name(session_id)}={token}", "HttpOnly", "SameSite=Lax",
             f"Path=/api/v1/playback/s/{session_id}/", f"Max-Age={max_age}"]
    if settings.SESSION_COOKIE_SECURE:
        parts.append("Secure")
    return "; ".join(parts)
