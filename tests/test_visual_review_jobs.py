"""Exercise the opt-in review queue and authorization against isolated services."""
import uuid
import os

import pytest
from rq import Queue, SimpleWorker
from rq.timeouts import TimerDeathPenalty
from sqlalchemy import delete

from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.services import visual_review_jobs as reviews
from tests.test_visual_fingerprints import sample


class TestWorker(SimpleWorker):
    __test__ = False
    if os.name == "nt":
        death_penalty_class = TimerDeathPenalty


def test_review_queue_scope_and_revocation(monkeypatch):
    owner, other = uuid.uuid4(), uuid.uuid4()
    ids = [uuid.uuid4() for _ in range(3)]
    monkeypatch.setattr(reviews.shutil, "which", lambda name: name)
    monkeypatch.setattr(reviews, "fingerprint_file", lambda *args: sample())
    with SyncSessionLocal() as db:
        for uid in (owner, other):
            db.add(User(id=uid, username=str(uid), email=f"{uid}@example.invalid",
                        hashed_password="test-only", role=UserRole.OWNER))
        db.flush()
        for index, vid in enumerate(ids):
            db.add(Video(id=vid, user_id=owner if index < 2 else other,
                         title=f"Review {index}", source_filename="test.mp4",
                         status=VideoStatus.READY, active_generation_id=uuid.uuid4()))
        db.commit()
    try:
        assert reviews.review_status(owner, "OWNER")["status"] == "idle"
        assert reviews.enqueue_review(owner, "OWNER")["status"] == "queued"
        assert reviews.enqueue_review(owner, "OWNER")["status"] == "queued"
        with reviews.connection() as redis:
            TestWorker([Queue(reviews.QUEUE, connection=redis)], connection=redis).work(burst=True)
        result = reviews.review_status(owner, "OWNER")
        assert result["status"] == "finished"
        assert result["result"]["indexed"] == 2
        pair, = result["result"]["candidates"]
        assert {pair["left"]["id"], pair["right"]["id"]} == {str(v) for v in ids[:2]}
        assert reviews.review_status(owner, "ADMIN")["status"] == "idle"
        with SyncSessionLocal() as db:
            db.get(User, owner).role = UserRole.USER
            db.commit()
        with pytest.raises(PermissionError):
            reviews.run_review(str(owner), "OWNER")
    finally:
        with reviews.connection() as redis:
            from rq.job import Job
            from rq.exceptions import NoSuchJobError
            try:
                Job.fetch(reviews.job_id(owner), connection=redis).delete()
            except NoSuchJobError:
                pass
        with SyncSessionLocal() as db:
            db.execute(delete(Video).where(Video.id.in_(ids)))
            db.execute(delete(User).where(User.id.in_([owner, other])))
            db.commit()
