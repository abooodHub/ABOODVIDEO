"""Regression coverage for durable progress, insights and library-wide matching."""
import time
import uuid

import pytest
from sqlalchemy import delete
from app.models.video import Video, VideoStatus
from app.services.viewer_progress import viewer_key, save_progress, get_progress
from app.services.playback_insights import record_insight, insight_totals
from app.services import visual_review_jobs as reviews
from app.core.redis import get_cache_client
from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from tests.test_visual_fingerprints import sample


def test_viewer_identity_is_stable_and_private():
    uid = str(uuid.uuid4())
    assert viewer_key({"user_id": uid}) == viewer_key({"user_id": uid})
    assert viewer_key({"user_id": "anonymous"}) is None
    def external(expiry, quality):
        return {"user_id": "anonymous", "external_identity_provider": "ok-donghua:embed",
                "external_identity_subject": f"123:{expiry}:{quality}"}
    a = external(int(time.time()) + 60, "720p")
    b = external(int(time.time()) + 120, "2160p")
    assert viewer_key(a) == viewer_key(b) != viewer_key({"user_id": uid})
    assert viewer_key(external(1, "720p")) is None
    assert viewer_key({**a, "external_identity_provider": "preview"}) is None


@pytest.mark.asyncio
async def test_progress_scoping_and_stale_updates(db_session, test_user):
    video = Video(id=uuid.uuid4(), user_id=test_user.id, title="Progress",
                  source_filename="test.mp4", status=VideoStatus.READY, source_duration_seconds=120)
    db_session.add(video)
    await db_session.commit()
    session = {"user_id": str(test_user.id), "created_at": "100"}
    try:
        assert (await get_progress(db_session, session, video.id))["progress"] is None
        await save_progress(db_session, session, "device-a", video, 40, 120, 2)
        await save_progress(db_session, session, "device-a", video, 20, 120, 1)
        assert (await get_progress(db_session, session, video.id))["progress"]["position"] == 40
        await save_progress(db_session, {**session, "created_at": "101"}, "device-b", video, 60, 120, 1)
        await save_progress(db_session, session, "device-a", video, 80, 120, 3)
        assert (await get_progress(db_session, session, video.id))["progress"]["position"] == 60
        assert not (await get_progress(db_session, {"user_id": "anonymous"}, video.id))["enabled"]
        with pytest.raises(ValueError):
            await save_progress(db_session, session, "device-a", video, 10, 500, 4)
        await save_progress(db_session, {**session, "created_at": "102"}, "device-c", video, 120, 120, 1)
        assert (await get_progress(db_session, session, video.id))["progress"] is None
    finally:
        await db_session.delete(video)
        await db_session.commit()


@pytest.mark.asyncio
async def test_insight_totals_are_scoped():
    cache = get_cache_client()
    a, b = uuid.uuid4(), uuid.uuid4()
    await record_insight(cache, a, "startup", 400, {"720p": 1024})
    await record_insight(cache, a, "switch", 250)
    await record_insight(cache, a, "playing", 9000)
    await record_insight(cache, a, "stall", 1000)
    await record_insight(cache, b, "startup", 900, {"1080p": 2048})
    result = await insight_totals(cache, str(a), 1)
    assert result["startup_ms"] == 400 and result["switch_ms"] == 250
    assert result["stall_percent"] == 10 and result["quality_bytes"]["720p"] == 1024
    assert result["quality_bytes"]["1080p"] == 0
    assert (await insight_totals(cache, None, 1))["startup_ms"] == 650


def test_review_crosses_batch_boundary_and_reuses_index(monkeypatch):
    owner = uuid.uuid4()
    ids = [uuid.UUID(int=1000000 + i) for i in range(105)]
    monkeypatch.setattr(reviews.shutil, "which", lambda name: name)
    calls = []
    def fingerprint(path, *args):
        vid = uuid.UUID(path.parents[2].name)
        calls.append(vid)
        index = ids.index(vid)
        return sample(1 if index in (0, 104) else index + 10)
    monkeypatch.setattr(reviews, "fingerprint_file", fingerprint)
    with SyncSessionLocal() as db:
        db.add(User(id=owner, username=str(owner), email=f"{owner}@example.invalid",
                    hashed_password="test-only", role=UserRole.OWNER, is_active=True))
        db.flush()
        db.add_all(Video(id=v, user_id=owner, title=str(v), source_filename="test.mp4",
                         status=VideoStatus.READY, active_generation_id=uuid.uuid4()) for v in ids)
        db.commit()
    try:
        first = reviews.run_review(str(owner), "OWNER")
        assert first["indexed"] == 105 and first["candidate_count"] >= 1
        from app.models.viewing_insights import VisualReviewMatch
        with SyncSessionLocal() as db:
            assert db.get(VisualReviewMatch, (uuid.UUID(first["scan_id"]), ids[0], ids[-1]))
        calls.clear()
        second = reviews.run_review(str(owner), "OWNER")
        assert second["indexed"] == 105 and not calls
        from sqlalchemy import text
        from app.workers.reconciler import prune_visual_matches
        with SyncSessionLocal() as db:
            db.execute(text("UPDATE visual_review_matches SET created_at=now()-interval '33 days' WHERE scan_id=:sid"), {"sid": first["scan_id"]})
            db.commit()
        assert prune_visual_matches() == 1
        with SyncSessionLocal() as db:
            assert db.get(VisualReviewMatch, (uuid.UUID(second["scan_id"]), ids[0], ids[-1]))
    finally:
        with SyncSessionLocal() as db:
            db.execute(delete(Video).where(Video.id.in_(ids)))
            db.execute(delete(User).where(User.id == owner))
            db.commit()
