"""Retry only confirmed abandoned jobs, within their original attempt limit."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update, exists, or_, and_
from sqlalchemy.orm import aliased

from app.core.config import settings
from app.models.audit import AuditLog
from app.models.video import TranscodeJob, TranscodeJobStatus, Video, VideoStatus

log = logging.getLogger(__name__)
ACTIVE = (TranscodeJobStatus.QUEUED, TranscodeJobStatus.PROBING,
          TranscodeJobStatus.PROCESSING, TranscodeJobStatus.VERIFYING)


async def recover_abandoned(db, enqueue, limit=20, video_ids=None):
    """Lock each video and retry its latest abandoned job. Enqueue after commit.

    An enqueue failure remains retryable on the next reconciliation cycle.
    The worker reuses verified rendition checkpoints through the normal pipeline.
    """
    if not settings.ENABLE_TRANSCODING:
        return 0
    newer = aliased(TranscodeJob)
    latest_only = ~exists(select(newer.id).where(newer.video_id == TranscodeJob.video_id,
        or_(newer.created_at > TranscodeJob.created_at,
            and_(newer.created_at == TranscodeJob.created_at, newer.id > TranscodeJob.id))))
    query = select(TranscodeJob).where(
        TranscodeJob.status == TranscodeJobStatus.FAILED,
        TranscodeJob.error_code.in_(("TRANSCODE_ABANDONED", "RECOVERY_ENQUEUE_FAILED")),
        TranscodeJob.completed_at >= datetime.now(timezone.utc) - timedelta(days=1),
        TranscodeJob.attempt < TranscodeJob.max_attempts, latest_only)
    if video_ids is not None:
        query = query.where(TranscodeJob.video_id.in_(video_ids))
    candidates = (await db.scalars(query.order_by(TranscodeJob.created_at.desc()).limit(limit))).all()
    recovered, seen = 0, set()
    for prior in candidates:
        if prior.video_id in seen or recovered >= limit:
            continue
        seen.add(prior.video_id)
        video = await db.scalar(select(Video).where(Video.id == prior.video_id).with_for_update())
        if not video or video.trashed_at is not None:
            await db.commit()
            continue
        latest = await db.scalar(select(TranscodeJob).where(TranscodeJob.video_id == video.id)
                                 .order_by(TranscodeJob.created_at.desc(), TranscodeJob.id.desc()).limit(1))
        if not latest or latest.id != prior.id or latest.status != TranscodeJobStatus.FAILED:
            await db.commit()
            continue
        snapshot = prior.configuration_snapshot
        if snapshot is None:
            from app.services.transcode_plan import build_transcode_configuration_snapshot
            snapshot = await build_transcode_configuration_snapshot(db)
        job = TranscodeJob(video_id=video.id, status=TranscodeJobStatus.QUEUED,
                           attempt=prior.attempt + 1, max_attempts=prior.max_attempts,
                           priority=prior.priority, configuration_snapshot=snapshot,
                           error_code="RECOVERY_ENQUEUE_PENDING")
        db.add(job)
        video.status = VideoStatus.QUEUED
        await db.flush()
        job_id, video_id, priority = job.id, video.id, job.priority
        db.add(AuditLog(action="transcode.auto_recovery", target_entity="transcode_job",
                        target_id=str(job_id), metadata_json={"prior_job_id": str(prior.id),
                                                               "attempt": job.attempt}))
        await db.commit()
        recovered += 1
    # A durable pending marker covers a crash between the database commit and
    # Redis enqueue. A deterministic RQ ID makes retrying delivery idempotent.
    pending_query = select(TranscodeJob).where(
        TranscodeJob.status == TranscodeJobStatus.QUEUED,
        TranscodeJob.error_code == "RECOVERY_ENQUEUE_PENDING")
    if video_ids is not None:
        pending_query = pending_query.where(TranscodeJob.video_id.in_(video_ids))
    pending = (await db.scalars(pending_query.limit(limit))).all()
    for job in pending:
        try:
            await enqueue(job.id, job.priority)
        except Exception as exc:
            log.warning("Could not enqueue recovered transcode: %s", type(exc).__name__)
            continue
        await db.execute(update(TranscodeJob).where(TranscodeJob.id == job.id,
            TranscodeJob.status == TranscodeJobStatus.QUEUED,
            TranscodeJob.error_code == "RECOVERY_ENQUEUE_PENDING").values(error_code=None))
        await db.commit()
    return recovered


async def enqueue_recovery(job_id, priority):
    import asyncio
    def send():
        from redis import Redis
        from rq import Queue
        from app.services.transcode_queue import TRANSCODE_FUNCTION
        with Redis.from_url(settings.REDIS_QUEUE_URL) as connection:
            queue = Queue("transcode", connection=connection)
            rq_id = "recovery-" + str(job_id)
            with connection.lock(rq_id + ":delivery", timeout=15, blocking_timeout=3):
                if not queue.fetch_job(rq_id):
                    queue.enqueue(TRANSCODE_FUNCTION, str(job_id), job_id=rq_id,
                                  job_timeout=settings.TRANSCODE_JOB_TIMEOUT_SECONDS,
                                  meta={"abv_priority": priority})
    await asyncio.to_thread(send)
