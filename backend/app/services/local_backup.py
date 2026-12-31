"""Daily encrypted PostgreSQL snapshots on the platform storage volume."""
import asyncio
import json
import logging
import os
import re
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.config import settings
from app.core.redis import get_cache_client
from app.services.database_backup import dump_database, encrypt_file

log = logging.getLogger(__name__)
PREFIX = "local-backup:v1:"
NAME = re.compile(r"abv-postgres-(\d{8})T(\d{6})Z-([0-9a-f]{32})\.dump\.enc")
_tasks = set()


def directory():
    return Path(settings.STORAGE_BASE_PATH) / "backups" / "postgres"


def snapshots():
    root = directory()
    if not root.exists():
        return []
    return sorted((p for p in root.iterdir() if NAME.fullmatch(p.name)
                   and not p.is_symlink() and p.is_file()), reverse=True)


def create_snapshot(now=None):
    now = now or datetime.now(timezone.utc)
    root = directory()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    import shutil
    if shutil.disk_usage(root).free < settings.STORAGE_MIN_FREE_BYTES:
        raise OSError("Insufficient free storage for backup")
    with tempfile.TemporaryDirectory(prefix=".backup-", dir=root) as tmp:
        plain, encrypted = Path(tmp) / "database.dump", Path(tmp) / "database.dump.enc"
        dump_database(plain)  # Includes pg_restore --list validation.
        if shutil.disk_usage(root).free < settings.STORAGE_MIN_FREE_BYTES + plain.stat().st_size:
            raise OSError("Insufficient free storage for encrypted backup")
        encrypt_file(plain, encrypted)
        with encrypted.open("r+b") as stream:
            os.fsync(stream.fileno())
        name = f"abv-postgres-{now:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex}.dump.enc"
        target = root / name
        os.replace(encrypted, target)
    # Only prune files created with our exact naming scheme after a successful snapshot.
    cutoff = now - timedelta(days=settings.LOCAL_BACKUP_KEEP_DAYS)
    for path in snapshots():
        match = NAME.fullmatch(path.name)
        try:
            stamp = datetime.strptime(match[1] + match[2], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            if stamp < cutoff and path != target:
                path.unlink()
        except (ValueError, OSError):
            log.warning("Could not prune an expired local backup")
    return {"name": target.name, "bytes": target.stat().st_size, "created_at": now.isoformat()}


async def run_backup(force=False):
    cache = get_cache_client()
    token = uuid.uuid4().hex
    if not await cache.set(PREFIX + "lock", token, nx=True, ex=14400):
        return False
    try:
        now = datetime.now(timezone.utc)
        if not force:
            today = next((p for p in snapshots() if p.name.startswith(f"abv-postgres-{now:%Y%m%d}T")), None)
            if today:
                await cache.set(PREFIX + "status", json.dumps({"state": "complete", "name": today.name,
                                                               "bytes": today.stat().st_size}))
                return False
            last = await cache.get(PREFIX + "attempt")
            if last and (now - datetime.fromisoformat(last)).total_seconds() < 3600:
                return False
        await cache.set(PREFIX + "attempt", now.isoformat(), ex=86400)
        await cache.set(PREFIX + "status", json.dumps({"state": "running", "at": now.isoformat()}))
        try:
            result = await asyncio.to_thread(create_snapshot, now)
            await cache.set(PREFIX + "status", json.dumps({"state": "complete", **result}))
        except Exception as exc:
            await cache.set(PREFIX + "status", json.dumps({"state": "failed", "at": now.isoformat(),
                                                           "error": type(exc).__name__}))
            log.warning("Local database backup failed: %s", type(exc).__name__)
        return True
    finally:
        await cache.eval("if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) end return 0",
                         1, PREFIX + "lock", token)


def start_backup():
    task = asyncio.create_task(run_backup(force=True))
    _tasks.add(task)
    def done(t):
        _tasks.discard(t)
        if not t.cancelled() and t.exception():
            log.warning("Local backup task failed: %s", type(t.exception()).__name__)
    task.add_done_callback(done)


async def maintenance():
    await asyncio.sleep(90)
    while True:
        try:
            if settings.LOCAL_BACKUP_ENABLED:
                try:
                    await run_backup()
                except Exception as exc:
                    log.warning("Backup scheduling failed: %s", type(exc).__name__)
            from app.services.restore_recovery import recover_restores, clean_restore_sessions
            await recover_restores()
            await asyncio.to_thread(clean_restore_sessions)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Platform maintenance failed: %s", type(exc).__name__)
        await asyncio.sleep(300)
