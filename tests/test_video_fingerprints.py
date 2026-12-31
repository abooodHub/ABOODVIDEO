"""Exact duplicate grouping, scope and safe legacy file handling."""
import uuid
import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.core.database import AsyncSessionLocal
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.models.upload import UploadSession, UploadSessionStatus
from app.models.package import PackageUploadSession, PackageFile
from app.models.audit import AuditLog
from sqlalchemy import text
from app.services.video_fingerprints import duplicate_groups, segment_bundle_fingerprint
from scripts.backfill_video_fingerprints import safe_source


def test_segment_fingerprint_is_order_independent_and_content_sensitive():
    a = [("720/1.ts", "A" * 64), ("720/2.ts", "b" * 64), ("sub.ass", "c" * 64)]
    assert segment_bundle_fingerprint(a) == segment_bundle_fingerprint(reversed(a))
    assert segment_bundle_fingerprint(a) != segment_bundle_fingerprint(a[:-2])
    assert segment_bundle_fingerprint([("sub.ass", "c" * 64)]) is None


def test_backfill_restricts_paths(tmp_path):
    root = tmp_path / "storage"
    root.mkdir()
    source = root / "video.mp4"
    source.write_bytes(b"test")
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"test")
    assert safe_source("video.mp4", [root]) == source.resolve()
    assert safe_source(str(outside), [root]) is None
    assert safe_source("../outside.mp4", [root]) is None
    assert safe_source("missing.mp4", [root]) is None


@pytest.mark.asyncio
async def test_groups_are_scoped_and_ignore_trash_and_unindexed():
    async with AsyncSessionLocal() as db:
        try:
            owner, other = uuid.uuid4(), uuid.uuid4()
            for uid in (owner, other):
                db.add(User(id=uid, username=str(uid), email=f"{uid}@example.invalid",
                            hashed_password="test-only", role=UserRole.OWNER))
            await db.flush()
            def video(user, title, digest=None, kind="file_sha256", **extra):
                return Video(id=uuid.uuid4(), user_id=user, title=title, source_filename="test.mp4",
                             status=VideoStatus.READY, source_sha256=digest,
                             source_fingerprint_kind=kind if digest else None, **extra)
            db.add_all([video(owner, "A", "a"*64), video(owner, "B", "a"*64),
                        video(other, "Private", "a"*64), video(owner, "Unknown"),
                        video(owner, "Different kind", "a"*64, "segment_bundle_sha256")])
            await db.flush()
            result = await duplicate_groups(db, owner, limit=1)
            assert result["total"] == 1 and result["unindexed"] == 1
            assert result["items"][0]["count"] == 2
            assert {v["title"] for v in result["items"][0]["videos"]} == {"A", "B"}
            assert (await duplicate_groups(db))["items"][0]["count"] == 3
            assert (await duplicate_groups(db, owner, page=2, limit=1))["items"] == []
        finally:
            await db.rollback()


@pytest.mark.asyncio
async def test_migration_backfills_verified_records_transactionally():
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("fingerprint_migration",
        root / "backend/migrations/versions/0024_video_fingerprints.py")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    async with AsyncSessionLocal() as db:
        try:
            owner = uuid.uuid4()
            ids = [uuid.uuid4() for _ in range(3)]
            generation = uuid.uuid4()
            now = datetime.now(timezone.utc)
            db.add(User(id=owner, username=str(owner), email=f"{owner}@example.invalid",
                        hashed_password="test-only", role=UserRole.OWNER))
            await db.flush()
            for i, vid in enumerate(ids):
                db.add(Video(id=vid, user_id=owner, title=f"Legacy {i}", source_filename="test.mp4",
                             status=VideoStatus.READY, active_generation_id=generation if i == 2 else None))
            await db.flush()
            db.add(UploadSession(video_id=ids[0], user_id=owner, status=UploadSessionStatus.COMPLETED,
                filename="test.mp4", file_size_bytes=1, chunk_size_bytes=1, total_chunks=1,
                temp_directory="test", final_sha256="a"*64, expires_at=now + timedelta(days=1)))
            db.add(AuditLog(action="VIDEO_DIRECT_IMPORTED", target_entity="video", target_id=str(ids[1]),
                            metadata_json={"source_sha256": "b"*64, "media_type": "hls"}))
            session_id = uuid.uuid4()
            db.add(PackageUploadSession(id=session_id, video_id=ids[2], status="READY",
                total_files=1, total_bytes=1, manifest_data={}, staging_path="test",
                target_generation_id=generation, expires_at=now + timedelta(days=1)))
            await db.flush()
            db.add(PackageFile(package_session_id=session_id, relative_path="720/1.ts",
                expected_size=1, expected_sha256="c"*64, media_type="segment", status="COMPLETED"))
            await db.flush()
            def rerun(session):
                connection = session.connection()
                with Operations.context(MigrationContext.configure(connection)):
                    migration.downgrade()
                    migration.upgrade()
                return connection.execute(text(
                    "SELECT id, source_sha256, source_fingerprint_kind FROM videos WHERE id IN "
                    "(:a, :b, :c)"), dict(zip(("a", "b", "c"), ids))).all()
            rows = {row.id: (row.source_sha256, row.source_fingerprint_kind)
                    for row in await db.run_sync(rerun)}
            assert rows[ids[0]] == ("a"*64, "file_sha256")
            assert rows[ids[1]] == ("b"*64, "hls_bundle_sha256")
            assert rows[ids[2]] == (segment_bundle_fingerprint([("720/1.ts", "c"*64)]),
                                    "segment_bundle_sha256")
        finally:
            await db.rollback()
