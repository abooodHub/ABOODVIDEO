"""Private S3-compatible replicas with verified local hydration and signed CDN delivery."""
import asyncio
import base64
import hashlib
import hmac
import json
import os
import tempfile
import time
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit
from uuid import UUID

from cryptography.fernet import Fernet
from app.core.config import settings
from app.core.logging import get_logger
from app.models.storage import StorageNode, StorageObject, StorageReplica

log = get_logger("object_storage")
_locks = [asyncio.Lock() for _ in range(64)]


def config_cipher():
    key = hmac.new(settings.SECRET_KEY.encode(), b"storage-node-credentials-v1", hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def seal_config(config):
    return config_cipher().encrypt(json.dumps(config).encode()).decode()


def open_config(value):
    return json.loads(config_cipher().decrypt(value.encode()))


def safe_path(value):
    if not isinstance(value, str) or not value or len(value.encode()) > 768 or "\\" in value or "\x00" in value:
        raise ValueError("Invalid object path")
    p = PurePosixPath(value)
    if p.is_absolute() or any(not x or x.startswith(".") for x in value.split("/")):
        raise ValueError("Invalid object path")
    return value


def object_key(video_id, generation_id, path):
    return f"abv/{UUID(str(video_id))}/{UUID(str(generation_id))}/{safe_path(path)}"


def generation_root(video_id, generation_id):
    return Path(settings.STORAGE_VIDEOS_PATH) / str(UUID(str(video_id))) / "generations" / str(UUID(str(generation_id)))


def local_path(video_id, generation_id, path):
    root = generation_root(video_id, generation_id).resolve()
    dest = (root / safe_path(path)).resolve()
    if root not in dest.parents:
        raise ValueError("Invalid object path")
    return dest


def s3_client(config):
    import boto3
    from botocore.config import Config
    return boto3.client("s3", endpoint_url=config["endpoint"], region_name=config.get("region") or "auto",
        aws_access_key_id=config["access_key"], aws_secret_access_key=config["secret_key"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                      connect_timeout=10, read_timeout=90, request_checksum_calculation="when_required", response_checksum_validation="when_required", retries={"max_attempts": 3, "mode": "standard"}))


def file_digest(path):
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def upload_verified(client, bucket, key, path, size, digest):
    import mimetypes
    from boto3.s3.transfer import TransferConfig
    client.upload_file(str(path), bucket, key, ExtraArgs={
        "Metadata": {"sha256": digest}, "ContentType": mimetypes.guess_type(str(path))[0] or "application/octet-stream",
        "CacheControl": "private, no-store",
    }, Config=TransferConfig(multipart_threshold=16*1024*1024, multipart_chunksize=16*1024*1024, max_concurrency=3))
    info = client.head_object(Bucket=bucket, Key=key)
    if info["ContentLength"] != size or info.get("Metadata", {}).get("sha256") != digest:
        raise IOError("Remote object verification failed")



def verify_remote(client, bucket, key, size, digest):
    body = client.get_object(Bucket=bucket, Key=key)["Body"]
    h, count = hashlib.sha256(), 0
    try:
        for chunk in iter(lambda: body.read(1024 * 1024), b""):
            count += len(chunk)
            if count > size:
                raise IOError("Remote object exceeds expected size")
            h.update(chunk)
        if count != size or h.hexdigest() != digest:
            raise IOError("Remote object checksum mismatch")
    finally:
        body.close()

def download_verified(client, bucket, key, destination, size, digest):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".abv-fetch-", dir=destination.parent)
    body = None
    try:
        with os.fdopen(fd, "wb") as out:
            body = client.get_object(Bucket=bucket, Key=key)["Body"]
            h = hashlib.sha256()
            count = 0
            for chunk in iter(lambda: body.read(1024 * 1024), b""):
                count += len(chunk)
                if count > size:
                    raise IOError("Remote object exceeds expected size")
                h.update(chunk)
                out.write(chunk)
        if count != size or h.hexdigest() != digest:
            raise IOError("Remote object checksum mismatch")
        os.replace(tmp, destination)
    finally:
        if body is not None:
            body.close()
        if os.path.exists(tmp):
            os.unlink(tmp)


def signed_cdn_url(config, key, seconds=60):
    from botocore.signers import CloudFrontSigner
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    private = serialization.load_pem_private_key(config["cdn_private_key"].encode(), password=None)
    signer = CloudFrontSigner(config["cdn_key_id"], lambda message: private.sign(message, padding.PKCS1v15(), hashes.SHA1()))
    url = config["cdn_base"].rstrip("/") + "/" + quote(key, safe="/~")
    return signer.generate_presigned_url(url, date_less_than=datetime.now(timezone.utc) + timedelta(seconds=seconds))


async def traffic(node_id, kind, size):
    if size <= 0:
        return
    from app.core.redis import get_cache_client
    from redis.exceptions import RedisError
    key = f"storage:traffic:{node_id}:{datetime.now(timezone.utc).date().isoformat()}:{kind}"
    try:
        redis = get_cache_client()
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incrby(key, int(size))
            pipe.expire(key, 45 * 86400)
            await pipe.execute()
    except RedisError:
        log.warning("Storage traffic counter unavailable")


async def candidates(db, video_id, generation_id, path):
    from sqlalchemy import select
    safe_path(path)
    return (await db.execute(select(StorageNode, StorageObject).join(
        StorageReplica, StorageReplica.node_id == StorageNode.id
    ).join(StorageObject, StorageObject.replica_id == StorageReplica.id).where(
        StorageReplica.video_id == video_id, StorageReplica.generation_id == generation_id,
        StorageObject.path == path, StorageNode.enabled.is_(True)
    ).order_by(StorageReplica.preferred.desc(), StorageReplica.verified_at.desc()))).all()


async def hydrate(db, video_id, generation_id, path):
    dest = local_path(video_id, generation_id, path)
    if dest.is_file():
        return True
    lock = _locks[hash(str(dest)) % len(_locks)]
    async with lock:
        if dest.is_file():
            return True
        rows = await candidates(db, video_id, generation_id, path)
        for node, obj in rows:
            def fetch():
                cfg = open_config(node.encrypted_config)
                client = s3_client(cfg)
                try:
                    download_verified(client, cfg["bucket"], object_key(video_id, generation_id, path), dest, obj.size, obj.sha256)
                finally:
                    client.close()
            try:
                await asyncio.to_thread(fetch)
                await traffic(node.id, "origin_read", obj.size)
                return True
            except Exception:
                log.warning("Storage replica read failed for node %s", node.id)
        return False


_cdn_check_until = 0
_cdn_enabled = False


async def cdn_available(db):
    global _cdn_check_until, _cdn_enabled
    if time.monotonic() >= _cdn_check_until:
        from sqlalchemy import select
        nodes = (await db.scalars(select(StorageNode).where(StorageNode.enabled.is_(True)))).all()
        _cdn_enabled = any(open_config(n.encrypted_config).get("cdn_base") for n in nodes)
        _cdn_check_until = time.monotonic() + 30
    return _cdn_enabled


async def cdn_redirect(db, video_id, generation_id, path):
    if Path(path).suffix.lower() not in (".ts", ".m4s") or not await cdn_available(db):
        return None
    for node, obj in await candidates(db, video_id, generation_id, path):
        cfg = open_config(node.encrypted_config)
        if cfg.get("cdn_base") and cfg.get("cdn_key_id") and cfg.get("cdn_private_key"):
            url = await asyncio.to_thread(signed_cdn_url, cfg, object_key(video_id, generation_id, path))
            await traffic(node.id, "cdn_estimate", obj.size)
            return url
    return None
