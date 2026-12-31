"""Restore private generation metadata and HLS keys without exposing them as media."""
import asyncio
from app.models.storage import StorageNode, StorageReplica
from app.services import hls_crypto
from app.services.object_storage import (generation_root, open_config, s3_client, download_verified, traffic, _locks, log)


async def restore_private(db, video_id, generation_id, kind):
    from sqlalchemy import select
    if kind == "hls.key":
        dest = hls_crypto.key_file_path(video_id, generation_id)
        field = StorageReplica.key_sha256
    elif kind == "metadata.json":
        dest = generation_root(video_id, generation_id) / hls_crypto.ENCRYPTION_META_FILENAME
        field = StorageReplica.meta_sha256
    else:
        raise ValueError("Unknown private object")
    if dest.is_file():
        return True
    async with _locks[hash(str(dest)) % len(_locks)]:
        if dest.is_file():
            return True
        rows = (await db.execute(select(StorageNode, field).join(StorageReplica,
            StorageReplica.node_id == StorageNode.id).where(StorageReplica.video_id == video_id,
            StorageReplica.generation_id == generation_id, StorageNode.enabled.is_(True),
            field.is_not(None)).order_by(StorageReplica.preferred.desc()))).all()
        for node, digest in rows:
            def fetch():
                cfg = open_config(node.encrypted_config)
                client = s3_client(cfg)
                key = f"abv-private/{video_id}/{generation_id}/{kind}"
                try:
                    size = client.head_object(Bucket=cfg["bucket"], Key=key)["ContentLength"]
                    if size > 65536:
                        raise ValueError("Private object too large")
                    download_verified(client, cfg["bucket"], key, dest, size, digest)
                    return size
                finally:
                    client.close()
            try:
                size = await asyncio.to_thread(fetch)
                await traffic(node.id, "origin_read", size)
                return True
            except Exception:
                log.warning("Private storage recovery failed for node %s", node.id)
        return False
