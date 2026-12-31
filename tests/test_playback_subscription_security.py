"""Isolated unit coverage for signed playback capabilities and plan checks."""
import os

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-bytes")
os.environ.setdefault("IP_PRIVACY_SALT", "unit-test-ip-salt-with-more-than-32-bytes")
os.environ.setdefault("POSTGRES_PASSWORD", "unit-test-password")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@127.0.0.1:15432/aboodvideo_test")
os.environ.setdefault("DATABASE_URL_SYNC", "postgresql+psycopg://test:test@127.0.0.1:15432/aboodvideo_test")

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.security.playback_jwt import issue_playback_jwt, verify_playback_jwt
from app.security.playback_session import session_allows_quality
from app.api.v1.playback import _filter_master_variants, _codec_allowed, _direct_source_allowed
from app.api.v1.playback import _effective_quality_policy


def test_admin_preview_can_inspect_existing_4k_without_changing_viewer_policy():
    viewer_policy = {"720p", "1080p"}
    assert "2160p" in _effective_quality_policy(
        {"authorization_type": "admin", "plan": "platform_admin"}, viewer_policy
    )
    for session in ({"authorization_type": "public", "plan": "platform_admin"},
                    {"authorization_type": "admin", "plan": "free"},
                    {"authorization_type": "share", "plan": "vip"}):
        assert _effective_quality_policy(session, viewer_policy) == viewer_policy
    assert "2160p" not in viewer_policy


@pytest.mark.parametrize("codec,family", [
    ("avc1.4d401f", "h264"),
    ("AVC1.640033", "h264"),
    ("avc3.42e01e", "h264"),
    ("hvc1.1.6.L120.B0", "h265"),
    ("hev1.2.4.L153.B0", "h265"),
])
def test_rfc6381_codec_entitlements(codec, family):
    assert _codec_allowed("720p", codec, {family})
    assert not _codec_allowed("720p", codec, {"h265" if family == "h264" else "h264"})


def test_unknown_codec_cannot_be_granted_by_quality_label():
    assert not _codec_allowed("720p-h264", "unknown", {"h264"})
from app.models.user import UserRole
from app.services.entitlements import playback_entitlement_for_user_db, playback_entitlement_for_user


def _issue(now=1_800_000_000):
    return issue_playback_jwt(
        user_id="user-1", video_id="video-1", session_id="session-1",
        plan="VIP", allowed_qualities=["360p", "720p", "1080p"],
        allow_hdr=True, allow_dolby_vision=True, policy_version=7,
        ttl_seconds=120, now=now,
    )


def test_signed_capability_is_bound_and_expires():
    token = _issue()
    assert verify_playback_jwt(token, video_id="video-1", session_id="session-1", now=1_800_000_001)
    assert verify_playback_jwt(token, video_id="other-video", session_id="session-1", now=1_800_000_001) is None
    assert verify_playback_jwt(token, video_id="video-1", session_id="other-session", now=1_800_000_001) is None
    assert verify_playback_jwt(token, video_id="video-1", session_id="session-1", now=1_800_000_121) is None


def test_signed_capability_rejects_payload_tampering():
    token = _issue()
    head, payload, signature = token.split(".")
    claims = json.loads(__import__("base64").urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["allowedQualities"].append("2160p")
    encoded = __import__("base64").urlsafe_b64encode(json.dumps(claims, separators=(",", ":")).encode()).rstrip(b"=").decode()
    assert verify_playback_jwt(f"{head}.{encoded}.{signature}", video_id="video-1", session_id="session-1", now=1_800_000_001) is None


def test_rotation_accepts_configured_previous_key_and_rejects_removed_key(monkeypatch):
    monkeypatch.setenv("PLAYBACK_JWT_KEYS_JSON", json.dumps({"old": "o" * 32, "new": "n" * 32}))
    monkeypatch.setenv("PLAYBACK_JWT_ACTIVE_KID", "old")
    token = _issue()
    monkeypatch.setenv("PLAYBACK_JWT_ACTIVE_KID", "new")
    assert verify_playback_jwt(token, video_id="video-1", session_id="session-1", now=1_800_000_001)
    monkeypatch.setenv("PLAYBACK_JWT_KEYS_JSON", json.dumps({"new": "n" * 32}))
    assert verify_playback_jwt(token, video_id="video-1", session_id="session-1", now=1_800_000_001) is None


def test_quality_session_uses_exact_plan_entitlements():
    session = {"max_quality_rank": "1080", "allowed_qualities": '["360p", "720p", "1080p"]'}
    assert session_allows_quality(session, "720p/index.m3u8")
    assert session_allows_quality(session, "720p-h264/seg_001.ts")
    assert not session_allows_quality(session, "480p/index.m3u8")
    assert not session_allows_quality(session, "2160p/seg_001.ts")


def test_master_filters_denied_quality_and_hevc_for_free():
    master = (
        '#EXTM3U\n'
        '#EXT-X-STREAM-INF:BANDWIDTH=2000000,RESOLUTION=1280x720,CODECS="avc1.64001f,mp4a.40.2"\n720p/index.m3u8\n'
        '#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720,CODECS="hvc1.1.6.L93.B0,mp4a.40.2"\n720p-h265/index.m3u8\n'
        '#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=3840x2160,CODECS="avc1.640033,mp4a.40.2"\n2160p/index.m3u8\n'
    )
    filtered = _filter_master_variants(master, 1080, allowed_ranks={720}, h264_only=True)
    assert "720p/index.m3u8" in filtered
    assert "720p-h265/index.m3u8" not in filtered
    assert "2160p/index.m3u8" not in filtered


def test_h265_permission_is_independent_of_resolution_and_h264():
    both_codecs = {"h264", "h265"}
    h264_only = {"h264"}
    assert _codec_allowed("720p", "h265", both_codecs)
    assert _codec_allowed("1080p", "hevc", both_codecs)
    assert not _codec_allowed("720p", "h265", h264_only)
    assert _codec_allowed("2160p", "h264", both_codecs)
    assert not session_allows_quality(
        {"max_quality_rank":"1080", "allowed_qualities":"[\"720p\",\"1080p\"]"}, "2160p/index.m3u8")
    assert not _codec_allowed("720p", None, both_codecs)


def test_master_playlist_filters_codec_separately_from_quality():
    master = (
        '#EXTM3U\n'
        '#EXT-X-STREAM-INF:BANDWIDTH=2000000,RESOLUTION=1280x720,CODECS="avc1.64001f,mp4a.40.2"\n720p-h264/index.m3u8\n'
        '#EXT-X-STREAM-INF:BANDWIDTH=1800000,RESOLUTION=1280x720,CODECS="hvc1.1.6.L93.B0,mp4a.40.2"\n720p-h265/index.m3u8\n'
        '#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1920x1080,CODECS="hvc1.1.6.L120.B0,mp4a.40.2"\n1080p-h265/index.m3u8\n'
    )
    free = _filter_master_variants(master, 1080, allowed_ranks={720, 1080},
                                   allowed_codecs={"h264", "h265"})
    assert "720p-h264/index.m3u8" in free
    assert "720p-h265/index.m3u8" in free
    assert "1080p-h265/index.m3u8" in free
    h264_only = _filter_master_variants(master, 1080, allowed_ranks={720, 1080},
                                        allowed_codecs={"h264"})
    assert "720p-h264/index.m3u8" in h264_only
    assert "720p-h265/index.m3u8" not in h264_only
    assert "1080p-h265/index.m3u8" not in h264_only


def test_direct_source_mp4_obeys_quality_plan_and_codec():
    source = SimpleNamespace(is_ready=True, is_vip_only=False, resolution_height=1080, video_codec="h264")
    free_session = {"max_quality_rank": "1080", "allowed_qualities": '["720p", "1080p"]'}
    assert _direct_source_allowed(free_session, {"plan":"free"}, source, {"720p", "1080p"})
    assert not _direct_source_allowed(free_session, {"plan":"free"}, source, {"720p"})
    source.video_codec = "hevc"
    free_session["allowed_codecs"] = '["h264"]'
    assert not _direct_source_allowed(free_session, {"plan":"free"}, source, {"1080p"})
    free_session["allowed_codecs"] = '["h264", "h265"]'
    assert _direct_source_allowed(free_session, {"plan":"free"}, source, {"1080p"})


@pytest.mark.asyncio
async def test_expired_explicit_subscription_falls_back_to_free():
    user = SimpleNamespace(id="u1", is_active=True, role=UserRole.VIP, vip_until=None)
    plan = SimpleNamespace(code="VIP", is_active=True, allowed_qualities=["360p", "720p", "2160p"],
                           allow_hdr=True, allow_dolby_vision=True, max_concurrent_streams=3, policy_version=4)
    free_plan = SimpleNamespace(code="FREE", is_active=True, allowed_qualities=["360p", "480p", "720p", "1080p"],
                                allow_hdr=False, allow_dolby_vision=False, max_concurrent_streams=1, policy_version=2)
    row = SimpleNamespace(status="active", starts_at=datetime.now(timezone.utc)-timedelta(days=2),
                          expires_at=datetime.now(timezone.utc)-timedelta(seconds=1), plan=plan)

    class FakeDB:
        async def execute(self, statement):
            return SimpleNamespace(first=lambda: (row, free_plan))

        async def scalar(self, statement):
            return free_plan if "subscription_plans" in str(statement) else row

    entitlement = await playback_entitlement_for_user_db(FakeDB(), user)
    assert entitlement.plan == "FREE"
    assert not entitlement.allow_hdr
    assert max(map(lambda q: int(q.rstrip("p")), entitlement.allowed_qualities)) <= int(entitlement.max_quality.rstrip("p"))


def test_expired_legacy_vip_role_does_not_remain_vip():
    user = SimpleNamespace(is_active=True, role=UserRole.VIP,
                           vip_until=datetime.now(timezone.utc)-timedelta(seconds=1))
    assert playback_entitlement_for_user(user).plan == "FREE"


@pytest.mark.asyncio
async def test_unassigned_free_user_uses_editable_free_plan():
    user = SimpleNamespace(id="u2", is_active=True, role=UserRole.USER, vip_until=None)
    free_plan = SimpleNamespace(code="FREE", is_active=True, allowed_qualities=["360p", "480p", "1080p"],
                                allow_hdr=False, allow_dolby_vision=False, max_concurrent_streams=2, policy_version=9)

    class FakeDB:
        async def execute(self, statement):
            return SimpleNamespace(first=lambda: None)

        async def scalar(self, statement):
            return free_plan if "subscription_plans" in str(statement) else None

    entitlement = await playback_entitlement_for_user_db(FakeDB(), user)
    assert entitlement.plan == "FREE"
    assert entitlement.allowed_qualities == ("360p", "480p", "1080p")
    assert entitlement.max_concurrent_streams == 2


@pytest.mark.asyncio
async def test_non_rendition_assets_use_live_database_policy():
    from app.api.v1.playback import _enforce_quality
    from fastapi import HTTPException
    from uuid import uuid4

    ctx = {
        "video": SimpleNamespace(id=uuid4()),
        "session": {"max_quality_rank": "720", "allowed_qualities": '["360p", "480p", "720p"]',
                    "allowed_codecs": '["h264"]'},
        "principal": {"plan": "free"},
        "authz_snapshot": {"global_allowed": ["360p", "480p", "720p"], "renditions": []},
    }

    class LivePolicyDB:
        async def scalar(self, *_args, **_kwargs):
            return None

        async def execute(self, *_args, **_kwargs):
            return SimpleNamespace(scalar_one_or_none=lambda: None)

        async def scalars(self, *_args, **_kwargs):
            return SimpleNamespace(all=lambda: [])

    db = LivePolicyDB()
    for asset in ("poster.webp", "subtitles/sub-1.vtt", "fonts/font-1"):
        await _enforce_quality(ctx, asset, "session-1", db)

    with pytest.raises(HTTPException) as rejected:
        await _enforce_quality(ctx, "720p/seg_000.ts", "session-1", db)
    assert rejected.value.status_code == 403


@pytest.mark.asyncio
async def test_restored_redis_snapshot_cannot_restore_cancelled_vip(monkeypatch):
    """An RDB-restored authorization snapshot never overrides PostgreSQL."""
    import hashlib
    import time
    import uuid
    from app.security import playback_session as module
    from app.models.video import VideoStatus, VideoVisibility
    from app.services.entitlements import PlaybackEntitlement

    sid = "restored-session"
    uid, vid, gen = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    secret = "playback-secret"
    ph = hashlib.sha256(secret.encode()).hexdigest()
    now = int(time.time())
    session = {
        "revoked": "0", "expires_at": str(now + 900), "principal_hash": ph,
        "video_id": str(vid), "generation_id": str(gen), "user_id": str(uid),
        "authorization_type": "user", "last_seen_at": str(now),
        "max_quality_rank": "2160", "allowed_qualities": '["2160p"]',
        "allowed_codecs": '["h264", "h265"]',
    }
    principal = {"revoked": "0", "expires_at": str(now + 900), "user_id": str(uid)}
    class RestoredRedis:
        def __init__(self):
            self.data = {module._skey(sid): session, module._pkey(ph): principal}
            self.stale_reads = 0
        async def hgetall(self, key):
            return dict(self.data.get(key, {}))
        def pipeline(self, transaction=False):
            owner = self
            class Pipeline:
                def __init__(self): self.commands = []
                def hgetall(self, key): self.commands.append(key)
                async def execute(self): return [dict(owner.data.get(key, {})) for key in self.commands]
            return Pipeline()
        async def get(self, key):
            self.stale_reads += 1
            return json.dumps({"video": {"visibility": "public"}, "entitlement": "VIP"})
        async def setex(self, key, _ttl, value):
            self.data[key] = value
    redis_conn = RestoredRedis()
    video = SimpleNamespace(
        id=vid, status=VideoStatus.READY, trashed_at=None,
        active_generation_id=gen, visibility=VideoVisibility.PUBLIC,
        user_id=uid, share_id=None, share_revoked=False,
    )
    user = SimpleNamespace(id=uid, role=UserRole.USER, is_active=True, vip_until=None)
    class FakeDB:
        def __init__(self):
            self.calls = 0
        async def get(self, *_args, **_kwargs):
            return None
        async def execute(self, statement):
            self.calls += 1
            if self.calls == 1:
                free_plan = SimpleNamespace(code="FREE", is_active=True)
                return SimpleNamespace(first=lambda: (user, None, None, free_plan, False))
            return SimpleNamespace(all=lambda: [(video, None, None, None, None, None)])

    entitlement = PlaybackEntitlement(
        "FREE", "720p", False, False, ("360p", "720p"),
        allowed_codecs=("h264",), policy_version=8,
    )
    def current_from_postgres(_user, _row, _plan, _free_plan, _legacy):
        return entitlement
    monkeypatch.setattr("app.services.entitlements._resolve_subscription_rows", current_from_postgres)
    fake_db = FakeDB()
    ctx, reason = await module.verify_playback_session(fake_db, redis_conn, sid, secret)
    assert reason is None
    assert fake_db.calls == 2
    assert ctx["session"]["allowed_qualities"] == '["360p", "720p"]'
    assert ctx["session"]["max_quality_rank"] == "720"
    assert ctx["authz_snapshot"]["entitlement_allowed_qualities"] == ["360p", "720p"]
    assert ctx["authz_snapshot"]["transfer_policy"] == {
        "playback_kbps": 0, "upload_kbps": 0, "concurrent_uploads": 2,
    }
    assert redis_conn.stale_reads == 0


@pytest.mark.asyncio
async def test_redis_outage_returns_controlled_fail_closed_response():
    from fastapi import HTTPException, Request
    from redis.exceptions import ConnectionError as RedisConnectionError
    from app.api.v1.playback import _authorize_session
    from app.core.config import settings

    class UnavailableRedis:
        def pipeline(self, transaction=False):
            class UnavailablePipeline:
                def hgetall(self, *_args, **_kwargs):
                    return None
                async def execute(self):
                    raise RedisConnectionError("redis is unavailable")
            return UnavailablePipeline()

    request = Request({
        "type": "http", "method": "GET", "path": "/api/v1/playback/s/test/master.m3u8",
        "query_string": b"", "headers": [(b"cookie", f"{settings.PLAYBACK_COOKIE_NAME}=test-cookie".encode())], "scheme": "http",
        "server": ("test", 80), "client": ("127.0.0.1", 10000),
    })
    with pytest.raises(HTTPException) as unavailable:
        await _authorize_session(request, None, UnavailableRedis(), "session-test", "master.m3u8")
    assert unavailable.value.status_code == 503
    assert unavailable.value.headers["Retry-After"] == "2"
    assert unavailable.value.detail == "Playback authorization is temporarily unavailable"


def test_global_playback_policy_is_independent_of_encoder_and_fails_closed(monkeypatch):
    from app.api.v1.playback import _parse_viewer_quality_policy
    from app.core.config import settings
    monkeypatch.setattr(settings, "ENABLE_4K_TRANSCODING", False)
    assert "2160p" in _parse_viewer_quality_policy('["1080p", "2160p"]')
    assert _parse_viewer_quality_policy("not-json") == set()
    assert _parse_viewer_quality_policy("[]") == set()
    assert _parse_viewer_quality_policy('{"2160p": true}') == set()
    assert _parse_viewer_quality_policy('["1080p", "unknown"]') == {"1080p"}
