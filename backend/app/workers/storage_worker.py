"""Durable, single-job-at-a-time replication and scheduled backups."""
import json
import os
import signal
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert
from app.core.config import settings
from app.core.logging import get_logger
from app.models.video import Video, VideoStatus
from app.models.setting import SystemSetting
from app.models.storage import StorageNode, StorageReplica, StorageObject, StorageJob, StorageTraffic, StorageBackup, utcnow
from app.services import hls_crypto
from app.services.object_storage import (generation_root, local_path, safe_path, object_key, open_config,
    s3_client, file_digest, upload_verified, download_verified, verify_remote)

log = get_logger("storage_worker")
POLICY_KEY = "storage_replication_policy"
running = True


def private_key(video, generation, kind):
    return f"abv-private/{video}/{generation}/{kind}"


def policy(db):
    row = db.get(SystemSetting, POLICY_KEY)
    try:
        return {"auto_primary": False, "backup_node_id": None, **(json.loads(row.value) if row else {})}
    except (ValueError, TypeError):
        return {"auto_primary": False, "backup_node_id": None}


def schedule(db):
    cfg = policy(db)
    if not cfg["auto_primary"] and not cfg["backup_node_id"]:
        return
    nodes = list(db.scalars(select(StorageNode).where(StorageNode.enabled.is_(True))))
    if not nodes:
        return
    replicas = list(db.scalars(select(StorageReplica)))
    backups = list(db.scalars(select(StorageBackup).where(StorageBackup.status == "COMPLETE")))
    used = {n.id: sum(r.total_bytes for r in replicas if r.node_id == n.id)
            + sum(b.size for b in backups if b.node_id == n.id) for n in nodes}
    jobs = {(j.video_id, j.generation_id, j.node_id) for j in db.scalars(select(StorageJob))}
    for video in db.scalars(select(Video).where(Video.status == VideoStatus.READY,
                            Video.trashed_at.is_(None), Video.active_generation_id.is_not(None))):
        gen = video.active_generation_id
        existing = [r for r in replicas if r.video_id == video.id and r.generation_id == gen]
        targets = []
        backup = next((n for n in nodes if str(n.id) == cfg["backup_node_id"]), None)
        if cfg["auto_primary"] and not any(r.preferred for r in existing):
            eligible = [n for n in nodes if n != backup and (not n.capacity_bytes or
                        used[n.id] + max(1, video.source_size_bytes or 0) <= n.capacity_bytes)]
            if eligible:
                target = min(eligible, key=lambda n: (used[n.id] / n.capacity_bytes if n.capacity_bytes else 0, used[n.id], str(n.id)))
                targets.append((target, True))
                used[target.id] += max(1, video.source_size_bytes or 0)
        if backup:
            targets.append((backup, False))
        for node, preferred in targets:
            key = (video.id, gen, node.id)
            if key not in jobs and not any(r.node_id == node.id for r in existing):
                db.add(StorageJob(video_id=video.id, generation_id=gen, node_id=node.id, prefer=preferred))
                jobs.add(key)
    db.commit()


def inventory(root):
    if not root.is_dir():
        raise FileNotFoundError("Generation unavailable")
    result = []
    for p in root.rglob("*"):
        rel = p.relative_to(root).as_posix()
        if any(part.startswith(".") for part in rel.split("/")):
            continue
        if p.is_symlink():
            raise ValueError("Symlink in generation")
        if p.is_file():
            safe_path(rel)
            result.append((rel, *file_digest(p)))
    if not any(p == "master.m3u8" for p, _, _ in result):
        raise ValueError("Generation has no master playlist")
    return sorted(result)


def process(engine, job_id):
    with Session(engine) as db:
        job = db.get(StorageJob, job_id)
        node = db.get(StorageNode, job.node_id)
        video = db.get(Video, job.video_id)
        if not node or not node.enabled or not video or video.trashed_at or video.active_generation_id != job.generation_id:
            raise ValueError("Target or active generation unavailable")
        vid, gen, nid = job.video_id, job.generation_id, job.node_id
        root = generation_root(vid, gen)
        target_cfg = open_config(node.encrypted_config)
        target = s3_client(target_cfg)
        prior = list(db.scalars(select(StorageReplica).where(StorageReplica.video_id == vid,
                                   StorageReplica.generation_id == gen)))
        source_replica = next((r for r in prior if r.node_id != nid), None)
        if source_replica is None:
            source_replica = next((r for r in prior if r.node_id == nid), None)
        source_node = db.get(StorageNode, source_replica.node_id) if source_replica else None
        source_cfg = open_config(source_node.encrypted_config) if source_node else None
        source = s3_client(source_cfg) if source_cfg else None
        source_objects = list(db.scalars(select(StorageObject).where(StorageObject.replica_id == source_replica.id))) if source_replica else []
        entries = [(o.path, o.size, o.sha256) for o in source_objects] if source_objects else inventory(root)
        if not entries:
            raise ValueError("Empty generation")
        total = sum(size for _, size, _ in entries)
        used = sum(db.scalars(select(StorageReplica.total_bytes).where(StorageReplica.node_id == nid)))
        used += sum(db.scalars(select(StorageBackup.size).where(StorageBackup.node_id == nid, StorageBackup.status == "COMPLETE")))
        own = next((r for r in prior if r.node_id == nid), None)
        if node.capacity_bytes and used - (own.total_bytes if own else 0) + total > node.capacity_bytes:
            raise ValueError("Node capacity exceeded")
        db.commit()
        try:
            with tempfile.TemporaryDirectory(prefix="abv-storage-", dir=settings.STORAGE_TEMP_PATH) as tmp:
                for i, (path, size, digest) in enumerate(entries):
                    local = local_path(vid, gen, path)
                    if local.is_file() and file_digest(local) == (size, digest):
                        source_file = local
                    elif source:
                        source_file = Path(tmp) / "object"
                        download_verified(source, source_cfg["bucket"], object_key(vid, gen, path), source_file, size, digest)
                    else:
                        raise IOError("Local source missing or changed")
                    upload_verified(target, target_cfg["bucket"], object_key(vid, gen, path), source_file, size, digest)
                    meter(nid, "origin_write", size)
                    if job.evict_local:
                        verify_remote(target, target_cfg["bucket"], object_key(vid, gen, path), size, digest)
                        meter(nid, "origin_read", size)
                    if source_file != local and source_replica:
                        meter(source_replica.node_id, "origin_read", size)
                    if source_file == local and file_digest(local) != (size, digest):
                        raise IOError("Source changed during upload")
                    if i % 20 == 0:
                        db.execute(update(StorageJob).where(StorageJob.id == job_id).values(updated_at=utcnow()))
                        db.commit()
                private_hashes = {}
                for kind, local in (("hls.key", hls_crypto.key_file_path(vid, gen)),
                                    ("metadata.json", root / hls_crypto.ENCRYPTION_META_FILENAME)):
                    if local.is_file():
                        size, digest = file_digest(local)
                        source_file = local
                    else:
                        digest = (source_replica.key_sha256 if kind == "hls.key" else source_replica.meta_sha256) if source_replica else None
                        if not digest:
                            continue
                        key = private_key(vid, gen, kind)
                        info = source.head_object(Bucket=source_cfg["bucket"], Key=key)
                        size = info["ContentLength"]
                        source_file = Path(tmp) / "private"
                        download_verified(source, source_cfg["bucket"], key, source_file, size, digest)
                    upload_verified(target, target_cfg["bucket"], private_key(vid, gen, kind), source_file, size, digest)
                    private_hashes[kind] = digest
            # Publish the complete manifest only after all uploads have passed verification.
            replica = db.scalar(select(StorageReplica).where(StorageReplica.video_id == vid,
                StorageReplica.generation_id == gen, StorageReplica.node_id == nid))
            if not replica:
                replica = StorageReplica(video_id=vid, generation_id=gen, node_id=nid)
                db.add(replica)
                db.flush()
                db.add_all(StorageObject(replica_id=replica.id, path=p, size=s, sha256=h) for p, s, h in entries)
            if job.prefer:
                db.execute(update(StorageReplica).where(StorageReplica.video_id == vid,
                    StorageReplica.generation_id == gen).values(preferred=False))
            replica.preferred = job.prefer
            if job.evict_local:
                replica.local_evicted = True
            replica.total_bytes = total
            replica.key_sha256 = private_hashes.get("hls.key")
            replica.meta_sha256 = private_hashes.get("metadata.json")
            replica.verified_at = utcnow()
            db.commit()
            if job.evict_local:
                # Only remove verified immutable generation files. Private keys and sources stay local.
                for path, size, digest in entries:
                    local = local_path(vid, gen, path)
                    if local.is_file() and file_digest(local) != (size, digest):
                        raise IOError("Local file changed; eviction stopped")
                for path, _, _ in entries:
                    local = local_path(vid, gen, path)
                    if local.is_file():
                        local.unlink()
            job.status = "COMPLETE"
            job.error = None
            job.updated_at = utcnow()
            db.commit()
        finally:
            target.close()
            if source:
                source.close()


def run_once(engine):
    with Session(engine) as db:
        # Interrupted uploads are safe to retry because object keys are deterministic.
        db.execute(update(StorageJob).where(StorageJob.status == "RUNNING",
                   StorageJob.updated_at < utcnow() - timedelta(hours=6)).values(status="PENDING", updated_at=utcnow()))
        db.commit()
        schedule(db)
        job = db.scalar(select(StorageJob).where(StorageJob.status == "PENDING")
                        .order_by(StorageJob.created_at).with_for_update(skip_locked=True).limit(1))
        if not job:
            return False
        job.status = "RUNNING"
        job.updated_at = utcnow()
        job_id = job.id
        db.commit()
    try:
        process(engine, job_id)
    except Exception as exc:
        log.error("Storage job %s failed: %s", job_id, type(exc).__name__)
        with Session(engine) as db:
            job = db.get(StorageJob, job_id)
            if job:
                job.status = "FAILED"
                job.error = type(exc).__name__  # Never persist credentials or remote error bodies.
                job.updated_at = utcnow()
                db.commit()
    return True


def meter(node_id, kind, size):
    from redis import Redis
    from redis.exceptions import RedisError
    key = f"storage:traffic:{node_id}:{utcnow().date().isoformat()}:{kind}"
    try:
        with Redis.from_url(settings.REDIS_CACHE_URL, socket_timeout=3) as redis:
            with redis.pipeline(transaction=True) as pipe:
                pipe.incrby(key, size)
                pipe.expire(key, 45 * 86400)
                pipe.execute()
    except RedisError:
        log.warning("Storage traffic counter unavailable")



def backup_database(engine):
    from app.models.storage import StorageBackup
    from app.services.database_backup import dump_database, encrypt_file
    with Session(engine) as db:
        cfg = policy(db)
        if not cfg.get("database_backup") or not cfg.get("backup_node_id"):
            return
        node = db.get(StorageNode, UUID(cfg["backup_node_id"]))
        if not node or not node.enabled:
            return
        today = utcnow().date()
        backup = db.scalar(select(StorageBackup).where(StorageBackup.node_id == node.id, StorageBackup.day == today))
        if backup and (backup.status == "COMPLETE" or backup.updated_at > utcnow() - timedelta(hours=1)):
            return
        if not backup:
            backup = StorageBackup(node_id=node.id, day=today)
            db.add(backup)
        backup.status, backup.error, backup.updated_at = "RUNNING", None, utcnow()
        db.flush()
        bid, nid, cfg_node = backup.id, node.id, open_config(node.encrypted_config)
        db.commit()
    try:
        with tempfile.TemporaryDirectory(prefix="abv-db-backup-", dir=settings.STORAGE_TEMP_PATH) as tmp:
            plain, encrypted = Path(tmp) / "database.dump", Path(tmp) / "database.dump.enc"
            dump_database(plain)
            encrypt_file(plain, encrypted)
            size, digest = file_digest(encrypted)
            with Session(engine) as db:
                used = sum(db.scalars(select(StorageReplica.total_bytes).where(StorageReplica.node_id == nid)))
                used += sum(db.scalars(select(StorageBackup.size).where(StorageBackup.node_id == nid, StorageBackup.status == "COMPLETE")))
                capacity = db.get(StorageNode, nid).capacity_bytes
                if capacity and used + size > capacity:
                    raise ValueError("Backup exceeds node capacity")
            key = f"abv-backups/postgres/{today}/{bid}.dump.enc"
            client = s3_client(cfg_node)
            try:
                upload_verified(client, cfg_node["bucket"], key, encrypted, size, digest)
            finally:
                client.close()
            meter(nid, "origin_write", size)
        with Session(engine) as db:
            backup = db.get(StorageBackup, bid)
            backup.status, backup.object_key, backup.size, backup.sha256 = "COMPLETE", key, size, digest
            backup.updated_at = utcnow()
            db.commit()
    except Exception as exc:
        log.error("Database backup failed: %s", type(exc).__name__)
        with Session(engine) as db:
            backup = db.get(StorageBackup, bid)
            backup.status, backup.error, backup.updated_at = "FAILED", type(exc).__name__, utcnow()
            db.commit()

def prune_cache(engine, limit=100, age_seconds=3600):
    cutoff = time.time() - age_seconds
    removed = 0
    with Session(engine) as db:
        replicas = db.scalars(select(StorageReplica).where(StorageReplica.local_evicted.is_(True))).all()
        for replica in replicas:
            node = db.get(StorageNode, replica.node_id)
            if not node or not node.enabled:
                continue
            cfg = open_config(node.encrypted_config)
            client = s3_client(cfg)
            try:
                for obj in db.scalars(select(StorageObject).where(StorageObject.replica_id == replica.id)):
                    path = local_path(replica.video_id, replica.generation_id, obj.path)
                    if not path.is_file() or path.stat().st_mtime > cutoff:
                        continue
                    try:
                        head = client.head_object(Bucket=cfg["bucket"], Key=object_key(replica.video_id, replica.generation_id, obj.path))
                        if (head["ContentLength"] == obj.size and head.get("Metadata", {}).get("sha256") == obj.sha256
                                and file_digest(path) == (obj.size, obj.sha256)):
                            path.unlink(missing_ok=True)
                            removed += 1
                            if removed >= limit:
                                return removed
                    except Exception:
                        log.warning("Cache verification failed for node %s", node.id)
            finally:
                client.close()
    return removed


def flush_traffic(engine):
    from redis import Redis
    redis = Redis.from_url(settings.REDIS_CACHE_URL, decode_responses=True, socket_timeout=3)
    try:
        with Session(engine) as db:
            for key in redis.scan_iter("storage:traffic:*", count=200):
                try:
                    _, _, node, day, kind = key.split(":")
                    if kind not in ("origin_read", "origin_write", "cdn_estimate"):
                        continue
                    from datetime import date
                    value = int(redis.get(key) or 0)
                    stmt = insert(StorageTraffic).values(node_id=UUID(node), day=date.fromisoformat(day), kind=kind, bytes=value)
                    stmt = stmt.on_conflict_do_update(index_elements=["node_id", "day", "kind"],
                        set_={"bytes": __import__("sqlalchemy").func.greatest(StorageTraffic.bytes, stmt.excluded.bytes)})
                    db.execute(stmt)
                except (ValueError, TypeError):
                    continue
            db.commit()
    finally:
        redis.close()


def main():
    global running
    def stop(*_):
        global running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    engine = create_engine(settings.DATABASE_URL_SYNC, pool_pre_ping=True)
    guard = engine.connect()
    from sqlalchemy import text
    if not guard.scalar(text("SELECT pg_try_advisory_lock(731942081)")):
        guard.close()
        engine.dispose()
        return
    guard.commit()
    with Session(engine) as db:
        db.execute(update(StorageJob).where(StorageJob.status == "RUNNING").values(status="PENDING", updated_at=utcnow()))
        db.commit()
    try:
        last_prune = 0
        while running:
            try:
                if time.monotonic() - last_prune > 300:
                    prune_cache(engine)
                    last_prune = time.monotonic()
                flush_traffic(engine)
                if run_once(engine):
                    continue
                backup_database(engine)
            except Exception as exc:
                log.error("Storage worker cycle failed: %s", type(exc).__name__)
            for _ in range(30):
                if not running:
                    break
                time.sleep(1)
    finally:
        guard.close()
        engine.dispose()


if __name__ == "__main__":
    main()
