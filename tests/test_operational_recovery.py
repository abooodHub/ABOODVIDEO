"""Automatic retry is bounded and survives queue outages."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.video import TranscodeJob, TranscodeJobStatus, Video, VideoStatus
from app.services.transcode_recovery import recover_abandoned


@pytest.mark.asyncio
async def test_recovery_retries_once_and_redelivers_pending(db_session, test_user, monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_TRANSCODING", True)
    video = Video(id=uuid4(), user_id=test_user.id, title="Recovery fixture",
                  source_filename="test.mp4", status=VideoStatus.FAILED)
    db_session.add(video)
    await db_session.flush()
    prior = TranscodeJob(id=uuid4(), video_id=video.id, status=TranscodeJobStatus.FAILED,
                         attempt=1, max_attempts=3, priority=0, error_code="TRANSCODE_ABANDONED",
                         completed_at=datetime.now(timezone.utc),
                         created_at=datetime.now(timezone.utc) - timedelta(minutes=5),
                         configuration_snapshot={"fixture": True})
    db_session.add(prior)
    await db_session.commit()
    async def unavailable(*_):
        raise ConnectionError()
    assert await recover_abandoned(db_session, unavailable, video_ids=[video.id]) == 1
    jobs = (await db_session.scalars(select(TranscodeJob).where(TranscodeJob.video_id == video.id))).all()
    pending = next(j for j in jobs if j.id != prior.id)
    assert pending.attempt == 2 and pending.error_code == "RECOVERY_ENQUEUE_PENDING"
    assert pending.configuration_snapshot == {"fixture": True}
    delivered = []
    async def enqueue(job_id, priority):
        delivered.append(job_id)
    assert await recover_abandoned(db_session, enqueue, video_ids=[video.id]) == 0
    await db_session.refresh(pending)
    assert delivered == [pending.id] and pending.error_code is None
    assert await recover_abandoned(db_session, enqueue, video_ids=[video.id]) == 0
    assert delivered == [pending.id]


@pytest.mark.asyncio
async def test_recovery_does_not_retry_exhausted_or_ordinary_failures(db_session, test_user, monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_TRANSCODING", True)
    ids = []
    for code, attempt in [("TRANSCODE_ABANDONED", 3), ("ENCODER_FAILED", 1)]:
        video = Video(id=uuid4(), user_id=test_user.id, title="No retry", source_filename="test.mp4",
                      status=VideoStatus.FAILED)
        db_session.add(video)
        await db_session.flush()
        ids.append(video.id)
        db_session.add(TranscodeJob(video_id=video.id, status=TranscodeJobStatus.FAILED,
                                   attempt=attempt, max_attempts=3, error_code=code,
                                   completed_at=datetime.now(timezone.utc)))
    await db_session.commit()
    async def unexpected(*_):
        pytest.fail("Unexpected enqueue")
    assert await recover_abandoned(db_session, unexpected, video_ids=ids) == 0
