"""Measured HLS request mix for RC3/RC4 source roots on isolated local services.

This script is intentionally bounded to the disposable aboodvideo_test database,
loopback Redis, and generated media under ABOODVIDEO_TEST_STORAGE_PATH.
"""
from __future__ import annotations

import asyncio
import contextvars
import functools
import json
import logging
import os
import statistics
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from collections import defaultdict
from pathlib import Path
from types import MethodType

import httpx
try:
    import psutil
except ModuleNotFoundError:  # Alpine runtime image omits the optional process monitor.
    psutil = None
import redis.asyncio as redis
import uvicorn
from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


CODE_ROOT = Path(os.environ["ABV_CODE_ROOT"]).resolve()
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE_ROOT))
sys.path.insert(0, str(REPO_ROOT))

database = make_url(os.environ.get("DATABASE_URL", ""))
docker_test_topology = os.environ.get("ABV_BENCH_DOCKER_TOPOLOGY") == "abv-policy-test-suite"
loopback_database = database.host in {"127.0.0.1", "localhost"} and database.port in {15432, 25432, 35432}
isolated_docker_database = docker_test_topology and database.host == "postgres" and database.port == 5432
if (os.environ.get("ENVIRONMENT") != "test" or not (loopback_database or isolated_docker_database)
        or database.database != "aboodvideo_test"):
    raise SystemExit("Refusing HLS benchmark outside isolated aboodvideo_test")
for env_name in ("REDIS_QUEUE_URL", "REDIS_SESSION_URL", "REDIS_CACHE_URL"):
    candidate = make_url(os.environ.get(env_name, ""))
    loopback_redis = candidate.host in {"127.0.0.1", "localhost"} and candidate.port in {16379, 26379, 36379}
    isolated_docker_redis = docker_test_topology and candidate.host == "redis" and candidate.port == 6379
    if not (loopback_redis or isolated_docker_redis):
        raise SystemExit("Refusing HLS benchmark outside isolated loopback Redis")

from app.core.config import settings
from app.core.database import AsyncSessionLocal, async_engine
from app.main import create_application
from app.models.user import User, UserRole
from app.models.video import Video, VideoRendition, VideoStatus, VideoVisibility
from app.security.playback_jwt import issue_playback_jwt, playback_jwt_cookie_name
from app.security.playback_session import (
    create_playback_principal,
    create_playback_session,
    revoke_playback_session,
    _authz_snapshot_key,
    _pkey,
)

logging.disable(logging.INFO)

settings.DEBUG = False
settings.STORAGE_BASE_PATH = os.environ["ABOODVIDEO_TEST_STORAGE_PATH"]
settings.STORAGE_UPLOADS_PATH = str(Path(settings.STORAGE_BASE_PATH) / "uploads")
settings.STORAGE_VIDEOS_PATH = str(Path(settings.STORAGE_BASE_PATH) / "videos")
settings.STORAGE_TEMP_PATH = str(Path(settings.STORAGE_BASE_PATH) / "temp")
settings.STORAGE_PACKAGES_STAGING_PATH = str(Path(settings.STORAGE_BASE_PATH) / "staging" / "packages")
settings.SERVE_MEDIA_VIA_NGINX = os.environ.get("ABV_BENCH_X_ACCEL", "false").lower() == "true"
settings.WEB_CONCURRENCY = int(os.environ.get("ABV_UVICORN_WORKERS", "1"))

route_tag: contextvars.ContextVar[str] = contextvars.ContextVar("hls_route", default="setup")
query_counts: dict[str, int] = defaultdict(int)
sql_samples: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
phase_samples: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
db_pool_wait_ms: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
db_connection_hold_ms: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
transaction_ms: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
redis_pool_wait_ms: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
redis_pipeline_ms: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
lock_wait_samples: list[int] = []
event_loop_lag_ms: list[float] = []


def _record(target, key: str, started: float) -> None:
    tag = route_tag.get()
    if tag in {"master", "variant", "segment"}:
        target[tag][key].append((time.perf_counter() - started) * 1000)


def _sql_kind(statement: str) -> str:
    sql = " ".join(statement.lower().split())
    if "audit_logs" in sql:
        return "audit_revocation"
    if "user_subscriptions" in sql and "subscription_plans" in sql:
        return "subscription_join"
    if "user_subscriptions" in sql:
        return "subscription"
    if "from users" in sql:
        return "user"
    if "video_renditions" in sql and "videos" in sql:
        return "video_and_renditions"
    if "video_renditions" in sql:
        return "renditions"
    if "system_settings" in sql:
        return "quality_policy"
    return "other"


def _summary(values: list[float]) -> dict[str, float]:
    if not values:
        return {"count": 0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}
    return {"count": len(values), "p50_ms": pct(values, .50), "p95_ms": pct(values, .95),
            "max_ms": round(max(values), 2)}


def _install_request_profiling() -> None:
    from app.core.database import async_engine
    from app.core.redis import get_session_redis_pool
    from app.security import playback_jwt, playback_session
    from app.api.v1 import playback

    # Measure async SQLAlchemy queue wait separately from DBAPI execution time.
    pool = async_engine.sync_engine.pool
    original_do_get = pool._do_get
    @functools.wraps(original_do_get)
    def measured_do_get():
        started = time.perf_counter()
        try:
            return original_do_get()
        finally:
            _record(db_pool_wait_ms, "pool", started)
    pool._do_get = measured_do_get

    @event.listens_for(pool, "checkout")
    def _checkout(_dbapi_conn, record, _proxy):
        record.info["abv_checkout_at"] = time.perf_counter()

    @event.listens_for(pool, "checkin")
    def _checkin(_dbapi_conn, record):
        started = record.info.pop("abv_checkout_at", None)
        if started is not None:
            _record(db_connection_hold_ms, "connection", started)

    @event.listens_for(async_engine.sync_engine, "before_cursor_execute")
    def _sql_start(_conn, _cursor, _statement, _parameters, context, _many):
        context._abv_sql_started = time.perf_counter()

    @event.listens_for(async_engine.sync_engine, "after_cursor_execute")
    def _sql_end(_conn, _cursor, statement, _parameters, context, _many):
        started = getattr(context, "_abv_sql_started", None)
        tag = route_tag.get()
        if started is not None and tag in {"master", "variant", "segment"}:
            sql_samples[tag][_sql_kind(statement)].append((time.perf_counter() - started) * 1000)

    @event.listens_for(Session, "after_begin")
    def _transaction_start(session, _transaction, _connection):
        session.info["abv_tx_started"] = time.perf_counter()

    @event.listens_for(Session, "after_transaction_end")
    def _transaction_end(session, _transaction):
        started = session.info.pop("abv_tx_started", None)
        if started is not None:
            _record(transaction_ms, "transaction", started)

    redis_pool = get_session_redis_pool()
    original_redis_get = redis_pool.get_connection
    async def measured_redis_get(*args, **kwargs):
        started = time.perf_counter()
        try:
            return await original_redis_get(*args, **kwargs)
        finally:
            _record(redis_pool_wait_ms, "redis_pool", started)
    redis_pool.get_connection = measured_redis_get

    from redis.asyncio.client import Pipeline
    original_pipeline_execute = Pipeline.execute
    async def measured_pipeline_execute(self, *args, **kwargs):
        started = time.perf_counter()
        try:
            return await original_pipeline_execute(self, *args, **kwargs)
        finally:
            _record(redis_pipeline_ms, "redis_pipeline", started)
    Pipeline.execute = measured_pipeline_execute

    def timed(module, function_name: str, label: str):
        original = getattr(module, function_name)
        if asyncio.iscoroutinefunction(original):
            async def async_wrapper(*args, **kwargs):
                started = time.perf_counter()
                try:
                    return await original(*args, **kwargs)
                finally:
                    _record(phase_samples, label, started)
            setattr(module, function_name, async_wrapper)
        else:
            def sync_wrapper(*args, **kwargs):
                started = time.perf_counter()
                try:
                    return original(*args, **kwargs)
                finally:
                    _record(phase_samples, label, started)
            setattr(module, function_name, sync_wrapper)

    for module, name, label in (
        (playback_session, "verify_playback_session", "session_and_authority"),
        (playback_jwt, "verify_playback_jwt", "jwt_verify"),
        (playback, "_authorize_session", "route_authorization"),
        (playback, "_enforce_quality", "quality_policy"),
        (playback, "_resolve_generation_asset", "path_resolve"),
        (playback, "_build_master_playlist", "master_playlist_build"),
        (playback, "_variant_playlist_response", "variant_playlist_build"),
        (playback, "_media_file_response", "media_response_setup"),
    ):
        timed(module, name, label)


async def _monitor_event_loop(stop: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    interval = .01
    target = loop.time() + interval
    while not stop.is_set():
        await asyncio.sleep(max(0, target - loop.time()))
        now = loop.time()
        event_loop_lag_ms.append(max(0.0, (now - target) * 1000))
        target = now + interval


async def _prewarm_connection_pools(concurrent_sessions: int) -> None:
    """Establish the configured PG/Redis connections before timing the load."""
    pool_slots = settings.DATABASE_POOL_SIZE + settings.DATABASE_MAX_OVERFLOW
    contexts = [async_engine.connect() for _ in range(pool_slots)]
    connections = await asyncio.gather(*(context.__aenter__() for context in contexts))
    try:
        await asyncio.gather(*(connection.execute(text("SELECT 1")) for connection in connections))
        await asyncio.gather(*(connection.commit() for connection in connections))
    finally:
        await asyncio.gather(*(context.__aexit__(None, None, None) for context in contexts))

    from app.core.redis import get_session_redis_pool
    pool = get_session_redis_pool()
    redis_slots = min(settings.REDIS_POOL_MAX_CONNECTIONS, concurrent_sessions)

    async def acquire_and_ping():
        connection = await pool.get_connection("PING")
        try:
            await connection.send_command("PING")
            await connection.read_response()
        except BaseException:
            await pool.release(connection)
            raise
        return connection

    redis_connections = await asyncio.gather(*(acquire_and_ping() for _ in range(redis_slots)))
    await asyncio.gather(*(pool.release(connection) for connection in redis_connections))


def count_sql(_conn, _cursor, _statement, _parameters, _context, _executemany):
    tag = route_tag.get()
    if tag in {"master", "variant", "segment"}:
        query_counts[tag] += 1


def pct(samples: list[float], p: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    return round(ordered[min(len(ordered) - 1, int((len(ordered) - 1) * p))], 2)


def read_worker_profile() -> dict:
    """Read per-request timings emitted by the actual multi-process workers."""
    profile_dir = os.environ.get("ABV_WORKER_PROFILE_DIR")
    if not profile_dir:
        return {"available": False, "reason": "ABV_WORKER_PROFILE_DIR not set"}
    values: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    try:
        for path in Path(profile_dir).glob("worker-*.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                values[row["route"]][row["metric"]].append(float(row["ms"]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"available": False, "reason": type(exc).__name__}
    if not values:
        return {"available": False, "reason": "no worker timing records"}
    return {"available": True, "routes": {
        route: {
            metric: {"count": len(samples), "p50_ms": pct(samples, .50),
                     "p95_ms": pct(samples, .95), "max_ms": round(max(samples), 2)}
            for metric, samples in metrics.items()
        } for route, metrics in values.items()
    }}


async def main() -> None:
    count = int(sys.argv[1])
    if count not in {50, 100, 200}:
        raise SystemExit("Concurrent session count must be 50, 100 or 200")
    rounds = int(os.environ.get("ABV_BENCH_ROUNDS", "3"))
    sustain_seconds = float(os.environ.get("ABV_BENCH_SUSTAIN_SECONDS", "0"))
    segment_interval = float(os.environ.get("ABV_BENCH_SEGMENT_INTERVAL_SECONDS", "1"))
    ramp_seconds = float(os.environ.get("ABV_BENCH_RAMP_SECONDS", "30"))
    http_timeout = float(os.environ.get("ABV_BENCH_HTTP_TIMEOUT_SECONDS", "90"))
    storage_root = Path(settings.STORAGE_BASE_PATH).resolve()
    storage_root.mkdir(parents=True, exist_ok=True)
    video_id, generation_id, owner_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    user_ids = [uuid.uuid4() for _ in range(count)]
    media_dir = Path(settings.STORAGE_VIDEOS_PATH) / str(video_id) / "generations" / str(generation_id)
    (media_dir / "480p").mkdir(parents=True, exist_ok=True)
    (media_dir / "720p").mkdir(parents=True, exist_ok=True)
    media_roots = {
        quality: Path(os.environ.get(f"ABV_BENCH_MEDIA_{quality.upper()}", "")).resolve()
        for quality in ("480p", "720p")
    }
    for quality, source_root in media_roots.items():
        if (not source_root.is_dir() or not source_root.is_relative_to(storage_root)
                or not (source_root / "index.m3u8").is_file()):
            raise SystemExit(f"Missing isolated HLS media fixture for {quality}")
    segment_paths_by_quality = {}
    (media_dir / "master.m3u8").write_text(
        '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=700000,RESOLUTION=854x480,CODECS="avc1.4d401f,mp4a.40.2"\n'
        '480p/index.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=1800000,RESOLUTION=1280x720,CODECS="avc1.4d401f,mp4a.40.2"\n'
        '720p/index.m3u8\n', encoding="utf-8",
    )
    for quality in ("480p", "720p"):
        source_root = media_roots[quality]
        segment_files = sorted(source_root.glob("segment*.ts"))
        if not segment_files:
            raise SystemExit(f"No HLS segments found in the isolated {quality} fixture")
        shutil.copyfile(source_root / "index.m3u8", media_dir / quality / "index.m3u8")
        for source_segment in segment_files:
            shutil.copyfile(source_segment, media_dir / quality / source_segment.name)
        segment_paths_by_quality[quality] = [
            f"{quality}/{segment.name}" for segment in segment_files
        ]

    async with AsyncSessionLocal() as db:
        db.add(User(id=owner_id, email=f"bench-owner-{owner_id}@test.local",
                    username=f"bench_owner_{owner_id.hex[:15]}", hashed_password="synthetic-fixture-hash",
                    role=UserRole.OWNER, is_active=True))
        db.add(Video(id=video_id, user_id=owner_id, title="Generated HLS benchmark fixture",
                     source_filename="generated.ts", source_size_bytes=1,
                     status=VideoStatus.READY, visibility=VideoVisibility.PUBLIC,
                     active_generation_id=generation_id,
                     master_playlist_path=f"videos/{video_id}/generations/{generation_id}/master.m3u8"))
        db.add_all([VideoRendition(
            video_id=video_id, quality_label=quality, resolution_width=width,
            resolution_height=height, is_vip_only=False, video_codec="h264", audio_codec="aac",
            playlist_path=f"videos/{video_id}/generations/{generation_id}/{quality}/index.m3u8",
            size_bytes=sum((media_dir / quality / segment.split("/", 1)[1]).stat().st_size
                           for segment in segment_paths_by_quality[quality]), is_ready=True,
        ) for quality, width, height in (("480p", 854, 480), ("720p", 1280, 720))])
        db.add_all([User(id=uid, email=f"bench-{uid}@test.local", username=f"bench_{uid.hex[:18]}",
                         hashed_password="synthetic-fixture-hash", role=UserRole.USER, is_active=True)
                    for uid in user_ids])
        await db.commit()

    redis_client = redis.from_url(settings.REDIS_SESSION_URL, decode_responses=True)
    sessions: list[tuple[str, str, str]] = []
    for uid in user_ids:
        principal_secret = await create_playback_principal(
            redis_client, user_id=str(uid), external_user_id=None, plan="free", max_quality="720p",
            download_allowed=False, concurrent_stream_limit=1,
            allowed_qualities=["360p", "480p", "720p"], allowed_codecs=["h264"],
        )
        sid = await create_playback_session(
            redis_client, principal_secret=principal_secret, video_id=video_id,
            generation_id=generation_id, authorization_type="public", max_quality="720p",
            allowed_qualities=["360p", "480p", "720p"], allowed_codecs=["h264"],
            download_allowed=False,
        )
        jwt = issue_playback_jwt(
            user_id=str(uid), video_id=str(video_id), session_id=sid, plan="FREE",
            allowed_qualities=["360p", "480p", "720p"], allowed_codecs=["h264"],
            allow_hdr=False, allow_dolby_vision=False, policy_version=1,
        )
        sessions.append((principal_secret, sid, jwt))

    app = create_application()
    # A lightweight request marker attributes SQL callbacks to the real HLS route.
    @app.middleware("http")
    async def mark_route(request, call_next):
        tag = request.url.path.rsplit("/", 1)[-1]
        kind = "master" if tag == "master.m3u8" else "variant" if tag == "index.m3u8" else "segment" if tag.endswith(".ts") else "other"
        token = route_tag.set(kind)
        try:
            return await call_next(request)
        finally:
            route_tag.reset(token)

    _install_request_profiling()
    event.listen(async_engine.sync_engine, "before_cursor_execute", count_sql)
    worker_count = int(os.environ.get("ABV_UVICORN_WORKERS", "1"))
    port = int(os.environ.get("ABV_BENCH_PORT", "28080"))
    bind_host = os.environ.get("ABV_BENCH_BIND_HOST", "127.0.0.1")
    server = None
    server_task = None
    worker_process = None
    if worker_count == 1:
        server = uvicorn.Server(uvicorn.Config(app, host=bind_host, port=port, log_level="error", access_log=False))
        server_task = asyncio.create_task(server.serve())
    else:
        child_env = os.environ.copy()
        existing_pythonpath = child_env.get("PYTHONPATH", "")
        child_env["PYTHONPATH"] = os.pathsep.join(
            part for part in (str(CODE_ROOT), str(REPO_ROOT), existing_pythonpath) if part
        )
        child_env["STORAGE_BASE_PATH"] = str(storage_root)
        child_env["STORAGE_UPLOADS_PATH"] = str(storage_root / "uploads")
        child_env["STORAGE_VIDEOS_PATH"] = str(storage_root / "videos")
        child_env["STORAGE_TEMP_PATH"] = str(storage_root / "temp")
        child_env["STORAGE_PACKAGES_STAGING_PATH"] = str(storage_root / "staging" / "packages")
        child_env["SERVE_MEDIA_VIA_NGINX"] = str(settings.SERVE_MEDIA_VIA_NGINX).lower()
        child_env["WEB_CONCURRENCY"] = str(worker_count)
        worker_process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:create_application", "--factory",
             "--host", bind_host, "--port", str(port), "--workers", str(worker_count),
             "--log-level", "error", "--no-access-log"],
            cwd=str(CODE_ROOT), env=child_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    try:
        ready = False
        for _ in range(100):
            if server is not None and server.started:
                ready = True
                break
            if worker_process is not None and worker_process.poll() is not None:
                raise RuntimeError(f"Benchmark Uvicorn worker master exited with {worker_process.returncode}")
            if server_task is not None and server_task.done():
                raise RuntimeError("Benchmark API server exited before startup")
            if worker_process is not None:
                try:
                    async with httpx.AsyncClient(trust_env=False, timeout=.5) as readiness_client:
                        response = await readiness_client.get(
                            f"http://127.0.0.1:{port}/api/v1/health/readiness",
                            headers={"Host": "test"},
                        )
                    if response.status_code == 200:
                        ready = True
                        break
                except (httpx.TransportError, asyncio.TimeoutError):
                    pass
            await asyncio.sleep(0.05)
        if not ready:
            raise RuntimeError("Benchmark API did not become HTTP ready within 5 seconds")
        http_base = os.environ.get("ABV_BENCH_HTTP_BASE", f"http://127.0.0.1:{port}").rstrip("/")
        endpoint = f"{http_base}/api/v1/playback/s/{{}}/{{}}"
        kind_paths = {
            "master": "master.m3u8",
            "variant": "720p/index.m3u8",
            "segment": "720p/segment000.ts",
        }
        latencies: dict[str, list[float]] = {kind: [] for kind in kind_paths}
        ttfb_latencies: dict[str, list[float]] = {kind: [] for kind in kind_paths}
        transfer_latencies: dict[str, list[float]] = {kind: [] for kind in kind_paths}
        status_counts: dict[str, dict[str, int]] = {kind: defaultdict(int) for kind in kind_paths}
        transfer_bytes: dict[str, int] = defaultdict(int)
        process = psutil.Process() if psutil is not None else None

        def server_processes():
            if psutil is None:
                return []
            if worker_process is None:
                return [process]
            try:
                root = psutil.Process(worker_process.pid)
                return [root, *root.children(recursive=True)]
            except psutil.Error:
                return []

        def api_cpu_times():
            if psutil is None:
                process_times = os.times()
                return process_times.user, process_times.system
            rows = []
            for item in server_processes():
                try:
                    rows.append(item.cpu_times())
                except psutil.Error:
                    continue
            return (sum(row.user for row in rows), sum(row.system for row in rows))

        def api_rss_bytes():
            if psutil is None:
                import resource
                return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
            total = 0
            for item in server_processes():
                try:
                    total += item.memory_info().rss
                except psutil.Error:
                    continue
            return total

        cpu_before = api_cpu_times()
        rss_peak = api_rss_bytes()
        pg_peak = 0
        pg_active_peak = 0
        done_monitor = asyncio.Event()

        async def monitor_postgres():
            nonlocal pg_peak, pg_active_peak, rss_peak
            marker = route_tag.set("monitor")
            while not done_monitor.is_set():
                async with AsyncSessionLocal() as monitor_db:
                    row = (await monitor_db.execute(text(
                        "SELECT count(*), count(*) FILTER (WHERE state='active'), "
                        "count(*) FILTER (WHERE wait_event_type='Lock') "
                        "FROM pg_stat_activity WHERE datname=current_database()"
                    ))).one()
                    pg_peak = max(pg_peak, int(row[0]))
                    pg_active_peak = max(pg_active_peak, int(row[1]))
                    lock_wait_samples.append(int(row[2]))
                rss_peak = max(rss_peak, api_rss_bytes())
                await asyncio.sleep(0.1)
            route_tag.reset(marker)

        async with AsyncSessionLocal() as db:
            before_stats = (await db.execute(text(
                "SELECT blks_hit, blks_read, xact_commit FROM pg_stat_database WHERE datname=current_database()"
            ))).one()
        warm_cookies = {
            settings.PLAYBACK_COOKIE_NAME: sessions[0][0],
            playback_jwt_cookie_name(sessions[0][1]): sessions[0][2],
        }
        await _prewarm_connection_pools(count)
        async with httpx.AsyncClient(trust_env=False, timeout=http_timeout,
                                     limits=httpx.Limits(max_connections=count + 20,
                                                         max_keepalive_connections=count)) as warm_client:
            warm_response = await warm_client.get(endpoint.format(sessions[0][1], kind_paths["master"]), cookies=warm_cookies)
            if warm_response.status_code != 200 or not warm_response.text.startswith("#EXTM3U"):
                raise AssertionError(f"HLS warmup failed: HTTP {warm_response.status_code} {warm_response.text[:120]}")
            for kind in kind_paths:
                route_tag.set(kind)
                warm = await warm_client.get(endpoint.format(sessions[0][1], kind_paths[kind]), cookies=warm_cookies)
                if warm.status_code != 200:
                    raise AssertionError(f"HLS {kind} warmup failed: HTTP {warm.status_code} {warm.text[:120]}")

            # Warm every independent session over a bounded ramp before any
            # measured window. This avoids mixing cold session startup with
            # the requested steady-state playback interval.
            ramp_started = time.monotonic()
            ramp_step = ramp_seconds / max(1, count)

            async def warm_viewer(index: int, row: tuple[str, str, str]) -> None:
                secret, sid, jwt = row
                await asyncio.sleep(index * ramp_step)
                cookies = {settings.PLAYBACK_COOKIE_NAME: secret,
                           playback_jwt_cookie_name(sid): jwt}
                warm_paths = (
                    ("master", kind_paths["master"]),
                    ("variant", kind_paths["variant"]),
                    ("segment", segment_paths_by_quality["720p"][index % len(segment_paths_by_quality["720p"])]),
                )
                for kind, path in warm_paths:
                    response = await warm_client.get(endpoint.format(sid, path), cookies=cookies)
                    if response.status_code != 200:
                        raise AssertionError(f"HLS {kind} ramp warmup failed: HTTP {response.status_code}")

            await asyncio.gather(*(warm_viewer(index, row) for index, row in enumerate(sessions)))
            ramp_elapsed = time.monotonic() - ramp_started
        query_counts.clear()
        sql_samples.clear()
        phase_samples.clear()
        db_pool_wait_ms.clear()
        db_connection_hold_ms.clear()
        transaction_ms.clear()
        redis_pool_wait_ms.clear()
        redis_pipeline_ms.clear()
        event_loop_lag_ms.clear()
        lock_wait_samples.clear()

        monitor_task = asyncio.create_task(monitor_postgres())
        loop_stop = asyncio.Event()
        loop_task = asyncio.create_task(_monitor_event_loop(loop_stop))
        started = time.perf_counter()
        async with httpx.AsyncClient(trust_env=False, timeout=http_timeout,
                                     limits=httpx.Limits(max_connections=count + 20,
                                                         max_keepalive_connections=count)) as client:
            async def viewer(index: int, row):
                secret, sid, jwt = row
                cookies = {settings.PLAYBACK_COOKIE_NAME: secret, playback_jwt_cookie_name(sid): jwt}
                async def request(kind: str, path: str) -> None:
                    start = time.perf_counter()
                    try:
                        body = bytearray()
                        async with client.stream("GET", endpoint.format(sid, path), cookies=cookies) as response:
                            ttfb = (time.perf_counter() - start) * 1000
                            ttfb_latencies[kind].append(ttfb)
                            async for chunk in response.aiter_bytes():
                                body.extend(chunk)
                            duration_ms = (time.perf_counter() - start) * 1000
                            latencies[kind].append(duration_ms)
                            transfer_latencies[kind].append(max(0.0, duration_ms - ttfb))
                            status_counts[kind][str(response.status_code)] += 1
                            transfer_bytes[kind] += len(body)
                            if response.status_code == 200 and kind in {"master", "variant"} and not bytes(body).startswith(b"#EXTM3U"):
                                status_counts[kind]["INVALID_MANIFEST"] += 1
                    except httpx.TransportError:
                        latencies[kind].append((time.perf_counter() - start) * 1000)
                        status_counts[kind]["TRANSPORT_ERROR"] += 1

                if sustain_seconds > 0:
                    phase_offset = index * segment_interval / max(1, count)
                    deadline = time.monotonic() + sustain_seconds + phase_offset
                    await asyncio.sleep(phase_offset)
                    next_segment = time.monotonic()
                    segment_index = 0
                    while time.monotonic() < deadline:
                        segments = segment_paths_by_quality["720p"]
                        await request("segment", segments[segment_index % len(segments)])
                        segment_index += 1
                        next_segment += segment_interval
                        delay = next_segment - time.monotonic()
                        if delay > 0:
                            await asyncio.sleep(delay)
                else:
                    for _ in range(rounds):
                        for kind, path in kind_paths.items():
                            await request(kind, path)
            await asyncio.gather(*(viewer(index, row) for index, row in enumerate(sessions)))
        elapsed = time.perf_counter() - started
        done_monitor.set()
        await monitor_task
        loop_stop.set()
        await loop_task
        cpu_after = api_cpu_times()
        async with AsyncSessionLocal() as db:
            after_stats = (await db.execute(text(
                "SELECT blks_hit, blks_read, xact_commit FROM pg_stat_database WHERE datname=current_database()"
            ))).one()
            active_connections = (await db.execute(text(
                "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()"
            ))).scalar_one()
        redis_memory = await redis_client.info("memory")
        result = {
            "code_root": str(CODE_ROOT), "sessions": count, "rounds": rounds,
            "mode": "sustained" if sustain_seconds > 0 else "concurrent_waves",
            "ramp_seconds_configured": ramp_seconds,
            "ramp_seconds_actual": round(ramp_elapsed, 2),
            "segment_interval_seconds": segment_interval if sustain_seconds > 0 else None,
            "requests_total": sum(map(len, latencies.values())),
            "duration_seconds": round(elapsed, 2), "requests_per_second": round(sum(map(len, latencies.values())) / elapsed, 2),
            "http": {kind: {
                "sample_count": len(latencies[kind]),
                "status_counts": dict(status_counts[kind]),
                "success_percent": (round(status_counts[kind].get("200", 0) / len(latencies[kind]) * 100, 2)
                                     if latencies[kind] else None),
                "p50_ms": pct(latencies[kind], .50), "p95_ms": pct(latencies[kind], .95),
                "p99_ms": pct(latencies[kind], .99),
                "ttfb_p50_ms": pct(ttfb_latencies[kind], .50),
                "ttfb_p95_ms": pct(ttfb_latencies[kind], .95),
                "transfer_p50_ms": pct(transfer_latencies[kind], .50),
                "transfer_p95_ms": pct(transfer_latencies[kind], .95),
                "bytes": transfer_bytes[kind],
                "sql_statements_per_request": (
                    round(query_counts[kind] / len(latencies[kind]), 3)
                    if worker_count == 1 and latencies[kind] else None
                ),
            } for kind in kind_paths},
            "media_fixture": {quality: {
                "segments": len(segment_paths_by_quality[quality]),
                "total_bytes": sum((media_dir / segment).stat().st_size
                                   for segment in segment_paths_by_quality[quality]),
                "mean_segment_bytes": round(sum((media_dir / segment).stat().st_size
                                                 for segment in segment_paths_by_quality[quality])
                                             / len(segment_paths_by_quality[quality])),
            } for quality in segment_paths_by_quality},
            "postgres": {
                "request_sql_calls": int(sum(query_counts.values())) if worker_count == 1 else None,
                "peak_connections": pg_peak,
                "peak_active": pg_active_peak, "connections_at_end": int(active_connections),
                "peak_lock_wait_connections": max(lock_wait_samples, default=0),
                "block_hits_delta": int(after_stats[0]) - int(before_stats[0]),
                "disk_blocks_delta": int(after_stats[1]) - int(before_stats[1]),
                "transaction_commits_delta": int(after_stats[2]) - int(before_stats[2]),
            },
            "redis": {"used_memory_bytes": int(redis_memory.get("used_memory", 0)),
                      "connected_clients": int((await redis_client.info("clients")).get("connected_clients", 0))},
            "api_process": {"workers": worker_count,
                            "cpu_user_seconds": round(cpu_after[0] - cpu_before[0], 2),
                            "cpu_system_seconds": round(cpu_after[1] - cpu_before[1], 2),
                "cpu_cores_consumed": (
                    round((cpu_after[0] - cpu_before[0] + cpu_after[1] - cpu_before[1]) / elapsed, 2)
                    if psutil is not None or worker_count == 1 else None
                ),
                "peak_rss_bytes": (int(rss_peak) if psutil is not None or worker_count == 1 else None)},
            "diagnostics": {
                "db_pool_wait": {route: {phase: _summary(values) for phase, values in phases.items()}
                                 for route, phases in db_pool_wait_ms.items()},
                "db_connection_hold": {route: {phase: _summary(values) for phase, values in phases.items()}
                                       for route, phases in db_connection_hold_ms.items()},
                "transaction": {route: {phase: _summary(values) for phase, values in phases.items()}
                                for route, phases in transaction_ms.items()},
                "redis_pool_wait": {route: {phase: _summary(values) for phase, values in phases.items()}
                                    for route, phases in redis_pool_wait_ms.items()},
                "redis_pipeline": {route: {phase: _summary(values) for phase, values in phases.items()}
                                   for route, phases in redis_pipeline_ms.items()},
                "sql_execution": {route: {kind: _summary(values) for kind, values in kinds.items()}
                                  for route, kinds in sql_samples.items()},
                "request_phases": {route: {phase: _summary(values) for phase, values in phases.items()}
                                   for route, phases in phase_samples.items()},
                "event_loop_lag": _summary(event_loop_lag_ms),
            },
            "worker_diagnostics": read_worker_profile(),
        }
        print(json.dumps(result, sort_keys=True))
    finally:
        if server is not None:
            server.should_exit = True
            if server_task is not None:
                await asyncio.gather(server_task, return_exceptions=True)
        if worker_process is not None:
            worker_process.terminate()
            try:
                await asyncio.wait_for(asyncio.to_thread(worker_process.wait), 10)
            except asyncio.TimeoutError:
                if psutil is not None:
                    try:
                        worker_children = psutil.Process(worker_process.pid).children(recursive=True)
                    except psutil.Error:
                        worker_children = []
                    for child in reversed(worker_children):
                        try:
                            child.terminate()
                        except psutil.Error:
                            pass
                    if worker_children:
                        _, worker_alive = psutil.wait_procs(worker_children, timeout=3)
                        for child in worker_alive:
                            try:
                                child.kill()
                            except psutil.Error:
                                pass
                worker_process.kill()
                await asyncio.to_thread(worker_process.wait)
        event.remove(async_engine.sync_engine, "before_cursor_execute", count_sql)
        for secret, sid, _ in sessions:
            await revoke_playback_session(redis_client, sid)
            await redis_client.delete(_authz_snapshot_key(sid), _pkey(__import__("hashlib").sha256(secret.encode()).hexdigest()))
        await redis_client.aclose()
        async with AsyncSessionLocal() as db:
            video = await db.get(Video, video_id)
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
        shutil.rmtree(storage_root / "videos" / str(video_id), ignore_errors=True)
        await async_engine.dispose()


asyncio.run(main())
