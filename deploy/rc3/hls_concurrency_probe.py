"""Isolated RC3 load probe using a production HLS master manifest copy."""
from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
import uuid
from pathlib import Path

import httpx
import redis.asyncio as redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import AsyncSessionLocal, async_engine
from app.models.user import User, UserRole
from app.models.video import Video, VideoRendition, VideoStatus, VideoVisibility
from app.security.playback_jwt import issue_playback_jwt, playback_jwt_cookie_name
from app.security.playback_session import (
    _authz_snapshot_key,
    _pkey,
    _plist_key,
    _skey,
    _user_sessions_key,
    _video_sessions_key,
    create_playback_principal,
    create_playback_session,
    revoke_playback_session,
)

SRC_VIDEO = uuid.UUID("159a4063-da8e-4b25-a18d-999af84f66cc")
SRC_GENERATION = uuid.UUID("1b6c8c0a-3c67-4cd0-8f42-cd34c9937174")
SRC_DATABASE_URL = (
    "postgresql+asyncpg://aboodvideo_user:rc3-local-test-only-password"
    "@postgres:5432/rc3_restore_test"
)
FIXTURE_PATH = Path("/tmp/production-hls-master-fixture.m3u8")
ROUNDS = int(__import__("os").environ.get("RC3_LOAD_ROUNDS", "5"))


async def main() -> None:
    if not FIXTURE_PATH.is_file():
        raise SystemExit("production HLS master fixture was not copied into the isolated test container")

    source_engine = create_async_engine(SRC_DATABASE_URL, pool_size=2, max_overflow=0)
    source_factory = async_sessionmaker(source_engine, expire_on_commit=False)
    async with source_factory() as source_db:
        original = await source_db.get(Video, SRC_VIDEO)
        if original is None or original.active_generation_id != SRC_GENERATION:
            raise RuntimeError("restored production HLS metadata is unavailable")
        original_renditions = (await source_db.scalars(
            select(VideoRendition).where(VideoRendition.video_id == SRC_VIDEO)
        )).all()
        rendition_data = [
            {
                "quality_label": r.quality_label,
                "resolution_width": r.resolution_width,
                "resolution_height": r.resolution_height,
                "is_vip_only": r.is_vip_only,
                "video_codec": r.video_codec,
                "audio_codec": r.audio_codec,
                "video_bitrate": r.video_bitrate,
                "audio_bitrate": r.audio_bitrate,
                "playlist_path": r.playlist_path,
                "size_bytes": r.size_bytes,
                "is_ready": r.is_ready,
            }
            for r in original_renditions
        ]
    await source_engine.dispose()

    count = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    if count not in {50, 100, 200}:
        raise SystemExit("session count must be 50, 100, or 200")
    user_ids = [uuid.uuid4() for _ in range(count)]
    owner_id = uuid.uuid4()
    fixture_video_id = SRC_VIDEO
    generation_id = SRC_GENERATION
    video_dir = Path(settings.STORAGE_VIDEOS_PATH) / str(fixture_video_id) / "generations" / str(generation_id)
    video_dir.mkdir(parents=True, exist_ok=True)
    (video_dir / "master.m3u8").write_bytes(FIXTURE_PATH.read_bytes())

    async with AsyncSessionLocal() as db:
        db.add(User(id=owner_id, email=f"load-owner-{owner_id}@test.local",
                    username=f"load_owner_{owner_id.hex[:14]}", hashed_password="unused-test-hash",
                    role=UserRole.OWNER, is_active=True))
        db.add(Video(
            id=fixture_video_id, user_id=owner_id,
            title="Production HLS master load fixture", source_filename="fixture.mp4",
            source_size_bytes=1, is_test_content=True, source_duration_seconds=1.0,
            status=VideoStatus.READY, visibility=VideoVisibility.PUBLIC,
            active_generation_id=generation_id,
            master_playlist_path=f"generations/{generation_id}/master.m3u8",
        ))
        db.add_all([VideoRendition(video_id=fixture_video_id, **item) for item in rendition_data])
        for uid in user_ids:
            db.add(User(id=uid, email=f"load-{uid}@test.local", username=f"load_{uid.hex[:16]}",
                        hashed_password="unused-test-hash", role=UserRole.USER, is_active=True))
        await db.commit()

    redis_conn = redis.from_url(settings.REDIS_SESSION_URL, decode_responses=True)
    principals: list[tuple[str, str, str, str]] = []
    for uid in user_ids:
        secret = await create_playback_principal(
            redis_conn, user_id=str(uid), external_user_id=None, plan="free", max_quality="720p",
            download_allowed=False, concurrent_stream_limit=1,
            allowed_qualities=["360p", "480p", "720p"], allowed_codecs=["h264"],
        )
        sid = await create_playback_session(
            redis_conn, principal_secret=secret, video_id=fixture_video_id,
            generation_id=generation_id, authorization_type="public", max_quality="720p",
            allowed_qualities=["360p", "480p", "720p"], allowed_codecs=["h264"],
            download_allowed=False,
        )
        jwt = issue_playback_jwt(
            user_id=str(uid), video_id=str(fixture_video_id), session_id=sid, plan="free",
            allowed_qualities=["360p", "480p", "720p"], allowed_codecs=["h264"],
            allow_hdr=False, allow_dolby_vision=False, policy_version=1,
        )
        principals.append((str(uid), secret, sid, jwt))

    monitor_engine = async_engine
    peak_connections = 0
    peak_active = 0
    monitor_done = asyncio.Event()

    async def connection_monitor() -> None:
        nonlocal peak_connections, peak_active
        async with monitor_engine.connect() as conn:
            while not monitor_done.is_set():
                row = (await conn.execute(text(
                    "SELECT count(*), count(*) FILTER (WHERE state='active') "
                    "FROM pg_stat_activity WHERE datname=current_database()"
                ))).one()
                peak_connections = max(peak_connections, int(row[0]))
                peak_active = max(peak_active, int(row[1]))
                await asyncio.sleep(0.05)

    headers = {"User-Agent": "ABV2-RC3-Isolated-HLS-Load/1.0", "Host": "localhost"}
    url = f"http://nginx/api/v1/playback/s/{{sid}}/master.m3u8"
    latencies: list[float] = []
    statuses: dict[str, int] = {}
    error_samples: list[dict[str, str]] = []
    bytes_received = 0

    async with AsyncSessionLocal() as db:
        await db.execute(text("SELECT pg_stat_statements_reset()"))
        before = (await db.execute(text(
            "SELECT xact_commit, blks_hit, blks_read FROM pg_stat_database "
            "WHERE datname=current_database()"
        ))).one()

    monitor = asyncio.create_task(connection_monitor())
    start = time.perf_counter()
    limits = httpx.Limits(max_connections=count + 20, max_keepalive_connections=count)
    timeout = httpx.Timeout(60.0, connect=10.0)
    async with httpx.AsyncClient(headers=headers, limits=limits, timeout=timeout, trust_env=False) as client:
        async def fetch(user_row: tuple[str, str, str, str]) -> None:
            nonlocal bytes_received
            user_id, secret, sid, jwt = user_row
            cookie_values = {
                settings.PLAYBACK_COOKIE_NAME: secret,
                playback_jwt_cookie_name(sid): jwt,
            }
            for _ in range(ROUNDS):
                request_start = time.perf_counter()
                response = await client.get(url.format(sid=sid), cookies=cookie_values)
                latencies.append((time.perf_counter() - request_start) * 1000)
                statuses[str(response.status_code)] = statuses.get(str(response.status_code), 0) + 1
                bytes_received += len(response.content)
                if response.status_code != 200 and len(error_samples) < 3:
                    error_samples.append({"status": str(response.status_code), "body": response.text[:180]})
                if response.status_code == 200 and not response.text.startswith("#EXTM3U"):
                    raise AssertionError("HLS master response did not contain an M3U8 playlist")

        await asyncio.gather(*(fetch(row) for row in principals))
    elapsed = time.perf_counter() - start
    monitor_done.set()
    await monitor

    async with AsyncSessionLocal() as db:
        after = (await db.execute(text(
            "SELECT xact_commit, blks_hit, blks_read FROM pg_stat_database "
            "WHERE datname=current_database()"
        ))).one()
        query_rows = (await db.execute(text(
            "SELECT coalesce(sum(calls), 0) FROM pg_stat_statements "
            "WHERE dbid=(SELECT oid FROM pg_database WHERE datname=current_database()) "
            "AND (query ILIKE '%FROM audit_logs%' OR query ILIKE '%FROM users%' "
            "OR query ILIKE '%FROM videos%' OR query ILIKE '%FROM video_renditions%' "
            "OR query ILIKE '%subscription_plans%' OR query ILIKE '%user_subscriptions%' "
            "OR query ILIKE '%FROM system_settings%' OR query ILIKE '%FROM video_subtitles%')"
        ))).scalar_one()
        total_sql_calls = (await db.execute(text(
            "SELECT coalesce(sum(calls), 0) FROM pg_stat_statements "
            "WHERE dbid=(SELECT oid FROM pg_database WHERE datname=current_database())"
        ))).scalar_one()
        current_connections = (await db.execute(text(
            "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()"
        ))).scalar_one()

    ordered = sorted(latencies)
    def pct(p: float) -> float:
        return round(ordered[min(len(ordered)-1, int((len(ordered)-1)*p))], 3)

    result = {
        "concurrent_sessions": count,
        "requests_per_session": ROUNDS,
        "total_requests": len(latencies),
        "status_counts": statuses,
        "error_samples": error_samples,
        "success_rate_percent": round(statuses.get("200", 0) / len(latencies) * 100, 2),
        "elapsed_seconds": round(elapsed, 3),
        "requests_per_second": round(len(latencies) / elapsed, 2),
        "latency_ms": {"p50": pct(.50), "p95": pct(.95), "p99": pct(.99), "mean": round(statistics.mean(latencies), 3)},
        "bytes_received": bytes_received,
        "postgres": {
            "query_calls_for_playback_tables": int(query_rows),
            "playback_table_queries_per_request": round(int(query_rows) / max(1, len(latencies)), 3),
            "all_statement_calls": int(total_sql_calls),
            "peak_connections": peak_connections,
            "peak_active_queries": peak_active,
            "connections_at_end": int(current_connections),
            "transaction_commits_delta": int(after[0]) - int(before[0]),
            "buffer_hits_delta": int(after[1]) - int(before[1]),
            "disk_blocks_read_delta": int(after[2]) - int(before[2]),
        },
    }
    print(json.dumps(result, sort_keys=True))

    for _, secret, sid, _ in principals:
        await revoke_playback_session(redis_conn, sid)
        await redis_conn.delete(_authz_snapshot_key(sid), _pkey(__import__("hashlib").sha256(secret.encode()).hexdigest()))
    await redis_conn.aclose()
    async with AsyncSessionLocal() as db:
        video = await db.get(Video, fixture_video_id)
        if video:
            await db.delete(video)
        owner = await db.get(User, owner_id)
        if owner:
            await db.delete(owner)
        for uid in user_ids:
            user = await db.get(User, uid)
            if user:
                await db.delete(user)
        await db.commit()
    import shutil
    shutil.rmtree(Path(settings.STORAGE_VIDEOS_PATH) / str(fixture_video_id), ignore_errors=True)


asyncio.run(main())
