"""Storage integrity, policy, and optional local S3-compatible integration tests."""
import asyncio
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal, sync_engine
from app.models.storage import StorageNode, StorageReplica, StorageObject, StorageJob, StorageTraffic, StorageBackup
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.models.setting import SystemSetting
from app.services.object_storage import (safe_path, object_key, seal_config, open_config, file_digest,
                                         hydrate, s3_client, signed_cdn_url)
from app.services.storage_recovery import restore_private
from app.services import hls_crypto
from app.workers.storage_worker import process, schedule, backup_database, POLICY_KEY


def test_safe_keys_and_encrypted_configuration():
    vid, gen = uuid.uuid4(), uuid.uuid4()
    assert object_key(vid, gen, "1080p/segment.ts").endswith("/1080p/segment.ts")
    for path in ("../secret", "/absolute", "a/../b", ".hidden", "a\\b", "a//b"):
        with pytest.raises(ValueError):
            safe_path(path)
    cfg = {"secret_key": "not-for-logs"}
    sealed = seal_config(cfg)
    assert cfg["secret_key"] not in sealed
    assert open_config(sealed) == cfg


def test_signed_cdn_url():
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    url = signed_cdn_url({"cdn_base": "https://cdn.example.test", "cdn_key_id": "test",
                          "cdn_private_key": pem}, "abv/a/segment.ts")
    assert url.startswith("https://cdn.example.test/abv/a/segment.ts?")
    assert "Signature=" in url and "Key-Pair-Id=test" in url


@pytest.mark.asyncio
@pytest.mark.skipif(not os.environ.get("ABOODVIDEO_TEST_S3_ENDPOINT"), reason="requires isolated S3-compatible service")
async def test_replication_eviction_recovery_and_backup(tmp_path, monkeypatch):
    endpoint = os.environ["ABOODVIDEO_TEST_S3_ENDPOINT"]
    monkeypatch.setattr(settings, "STORAGE_BASE_PATH", str(tmp_path))
    monkeypatch.setattr(settings, "STORAGE_VIDEOS_PATH", str(tmp_path / "videos"))
    monkeypatch.setattr(settings, "STORAGE_TEMP_PATH", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    uid, vid, gen, n1, n2 = [uuid.uuid4() for _ in range(5)]
    buckets = ["abv-test-" + uuid.uuid4().hex, "abv-test-" + uuid.uuid4().hex]
    configs = [{"endpoint": endpoint, "bucket": b, "region": "us-east-1",
                "access_key": "testing", "secret_key": "testing"} for b in buckets]
    clients = [s3_client(c) for c in configs]
    for c, bucket in zip(clients, buckets):
        c.create_bucket(Bucket=bucket)
    root = Path(settings.STORAGE_VIDEOS_PATH) / str(vid) / "generations" / str(gen)
    (root / "1080p").mkdir(parents=True)
    (root / "master.m3u8").write_text("#EXTM3U\\n", encoding="utf8")
    (root / "1080p" / "segment.ts").write_bytes(b"segment-data" * 100)
    meta = root / hls_crypto.ENCRYPTION_META_FILENAME
    meta.write_text('{"enabled":true}', encoding="utf8")
    key = hls_crypto.key_file_path(vid, gen)
    key.parent.mkdir(parents=True)
    key.write_bytes(b"0123456789abcdef")
    try:
        async with AsyncSessionLocal() as db:
            db.add(User(id=uid, username="s3_" + uid.hex[:12], email=uid.hex + "@example.test",
                        hashed_password="unused", role=UserRole.OWNER))
            await db.flush()
            db.add(Video(id=vid, user_id=uid, title="Storage test", source_filename="test.mp4",
                         status=VideoStatus.READY, active_generation_id=gen))
            db.add_all([StorageNode(id=n, name=str(n), encrypted_config=seal_config(cfg), enabled=True)
                        for n, cfg in zip((n1, n2), configs)])
            await db.flush()
            job = StorageJob(video_id=vid, generation_id=gen, node_id=n1, status="RUNNING",
                             prefer=True, evict_local=True)
            db.add(job)
            await db.flush()
            job_id = job.id
            await db.commit()
        await asyncio.to_thread(process, sync_engine, job_id)
        assert not (root / "1080p" / "segment.ts").exists()
        async with AsyncSessionLocal() as db:
            from types import SimpleNamespace
            from app.api.v1.playback import _resolve_generation_asset
            resolved, internal = await _resolve_generation_asset(
                {"video": SimpleNamespace(id=vid), "session": {"generation_id": str(gen)}}, "1080p/segment.ts", db)
            assert resolved.read_bytes() == b"segment-data" * 100
            assert internal.endswith("/1080p/segment.ts")
        key.unlink()
        meta.unlink()
        async with AsyncSessionLocal() as db:
            assert await restore_private(db, vid, gen, "metadata.json")
            assert await restore_private(db, vid, gen, "hls.key")
            assert key.read_bytes() == b"0123456789abcdef"
            db.add(SystemSetting(key=POLICY_KEY, value='{"auto_primary":false,"backup_node_id":"' + str(n2) + '"}'))
            await db.commit()
        await asyncio.to_thread(_schedule, sync_engine)
        async with AsyncSessionLocal() as db:
            backup = await db.scalar(select(StorageJob).where(StorageJob.video_id == vid, StorageJob.node_id == n2))
            assert backup
            backup_id = backup.id
        await asyncio.to_thread(process, sync_engine, backup_id)
        assert clients[1].head_object(Bucket=buckets[1], Key=object_key(vid, gen, "1080p/segment.ts"))["ContentLength"] == 1200
        from app.services import database_backup as backup_service
        monkeypatch.setattr(backup_service, "dump_database", lambda path: Path(path).write_bytes(b"test database dump"))
        async with AsyncSessionLocal() as db:
            row = await db.get(SystemSetting, POLICY_KEY)
            row.value = '{"auto_primary":false,"database_backup":true,"backup_node_id":"' + str(n2) + '"}'
            await db.commit()
        await asyncio.to_thread(backup_database, sync_engine)
        async with AsyncSessionLocal() as db:
            backup = await db.scalar(select(StorageBackup).where(StorageBackup.node_id == n2))
            assert backup.status == "COMPLETE"
            encrypted = tmp_path / "backup.enc"
            clients[1].download_file(buckets[1], backup.object_key, str(encrypted))
            restored = tmp_path / "restored.dump"
            backup_service.decrypt_file(encrypted, restored)
            assert restored.read_bytes() == b"test database dump"
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(SystemSetting).where(SystemSetting.key == POLICY_KEY))
            await db.execute(delete(Video).where(Video.id == vid))
            await db.execute(delete(StorageJob).where(StorageJob.node_id.in_([n1, n2])))
            await db.execute(delete(StorageBackup).where(StorageBackup.node_id.in_([n1, n2])))
            await db.execute(delete(StorageTraffic).where(StorageTraffic.node_id.in_([n1, n2])))
            await db.execute(delete(StorageNode).where(StorageNode.id.in_([n1, n2])))
            await db.execute(delete(User).where(User.id == uid))
            await db.commit()
        for client, bucket in zip(clients, buckets):
            try:
                objects = client.list_objects_v2(Bucket=bucket).get("Contents", [])
                if objects:
                    client.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": o["Key"]} for o in objects]})
                client.delete_bucket(Bucket=bucket)
            finally:
                client.close()


def _schedule(engine):
    from sqlalchemy.orm import Session
    with Session(engine) as db:
        schedule(db)


def test_database_backup_authenticated_encryption(tmp_path):
    from cryptography.exceptions import InvalidTag
    from app.services.database_backup import encrypt_file, decrypt_file
    source, encrypted, restored = [tmp_path / name for name in ("plain", "encrypted", "restored")]
    source.write_bytes(b"database contents" * 10000)
    encrypt_file(source, encrypted)
    decrypt_file(encrypted, restored)
    assert restored.read_bytes() == source.read_bytes()
    data = bytearray(encrypted.read_bytes())
    data[25] ^= 1
    encrypted.write_bytes(data)
    restored.unlink()
    with pytest.raises(InvalidTag):
        decrypt_file(encrypted, restored)
    assert not restored.exists()


@pytest.mark.asyncio
async def test_storage_api_hides_credentials_and_requires_admin():
    from httpx import ASGITransport, AsyncClient
    from app.main import app
    owner_id, user_id = uuid.uuid4(), uuid.uuid4()
    name = "node-" + uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(id=owner_id, username="owner_" + owner_id.hex[:12], email=owner_id.hex + "@example.test",
                 hashed_password="unused", role=UserRole.OWNER),
            User(id=user_id, username="user_" + user_id.hex[:12], email=user_id.hex + "@example.test",
                 hashed_password="unused", role=UserRole.USER)])
        await db.commit()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
            root = "/api/v1/admin/object-storage"
            assert (await client.get(root)).status_code == 401
            assert (await client.get(root, headers={"X-User-ID": str(user_id)})).status_code == 403
            headers = {"X-User-ID": str(owner_id)}
            bad = await client.post(root + "/nodes", headers=headers, json={"secret_key": "sensitive-value"})
            assert bad.status_code == 422 and "sensitive-value" not in bad.text
            created = await client.post(root + "/nodes", headers=headers, json={
                "name": name, "endpoint": "https://s3.example.test", "bucket": "private-bucket",
                "access_key": "access-sensitive", "secret_key": "secret-sensitive"})
            assert created.status_code == 200
            assert "secret-sensitive" not in created.text and "access-sensitive" not in created.text
            node_id = created.json()["id"]
            updated = await client.put(root + "/nodes/" + node_id, headers=headers,
                                       json={"storage_cost_gib_month": 0.03})
            assert updated.status_code == 200 and updated.json()["storage_cost_gib_month"] == 0.03
            async with AsyncSessionLocal() as db:
                node = await db.get(StorageNode, uuid.UUID(node_id))
                assert "secret-sensitive" not in node.encrypted_config
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(StorageNode).where(StorageNode.name == name))
            await db.execute(delete(User).where(User.id.in_([owner_id, user_id])))
            await db.commit()
