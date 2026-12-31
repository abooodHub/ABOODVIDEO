"""Library-wide, resumable visual review. Matches always require human review."""
import itertools
import subprocess
import uuid
import shutil
from collections import defaultdict
from pathlib import Path

from redis import Redis
from rq import Queue, get_current_job
from rq.exceptions import NoSuchJobError
from rq.job import Job
from sqlalchemy import func, select, tuple_
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.core.database import SyncSessionLocal
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.models.viewing_insights import VisualFingerprintRecord, VisualReviewMatch
from app.services.visual_fingerprints import (
    fingerprint_file, compare_fingerprints, VisualFingerprint, Frame, VERSION,
)

QUEUE = "visual-review"
BATCH_SIZE = 100
PAGE_SIZE = 30


def connection():
    return Redis.from_url(settings.REDIS_QUEUE_URL, socket_connect_timeout=3, socket_timeout=5)


def job_id(user_id):
    return "visual-review-" + str(user_id)


def _visible_filters(user_id, role):
    filters = [Video.trashed_at.is_(None), Video.status == VideoStatus.READY]
    if role != UserRole.ADMIN.value:
        filters.append(Video.user_id == user_id)
    return filters


def review_status(user_id, role, page=1):
    with connection() as redis:
        try:
            job = Job.fetch(job_id(user_id), connection=redis)
        except NoSuchJobError:
            return {"status": "idle"}
        if len(job.args) < 2 or job.args[1] != role:
            return {"status": "idle"}
        status = job.get_status(refresh=True)
        status = getattr(status, "value", status)
        result = {"status": status, "progress": job.meta.get("progress", 0),
                  "total": job.meta.get("total", 0)}
        if status != "finished":
            return result
        payload = job.return_value() or {}
    scan_id = payload.get("scan_id")
    if not scan_id:
        return {**result, "result": payload}  # previous short-lived job format
    with SyncSessionLocal() as db:
        visible = select(Video.id, Video.active_generation_id).where(*_visible_filters(user_id, role))
        conditions = [VisualReviewMatch.scan_id == uuid.UUID(scan_id),
            tuple_(VisualReviewMatch.left_id, VisualReviewMatch.left_generation_id).in_(visible),
            tuple_(VisualReviewMatch.right_id, VisualReviewMatch.right_generation_id).in_(visible)]
        total = db.scalar(select(func.count()).select_from(VisualReviewMatch).where(*conditions)) or 0
        page = min(max(1, page), max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
        rows = db.scalars(select(VisualReviewMatch).where(*conditions)
            .order_by(VisualReviewMatch.similarity.desc(), VisualReviewMatch.left_id, VisualReviewMatch.right_id)
            .offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)).all()
        ids = {v for row in rows for v in (row.left_id, row.right_id)}
        titles = dict(db.execute(select(Video.id, Video.title).where(Video.id.in_(ids))).all())
        candidates = [{"left": {"id": str(r.left_id), "title": titles[r.left_id]},
                       "right": {"id": str(r.right_id), "title": titles[r.right_id]},
                       "similarity": r.similarity, "matched": r.matched, "compared": r.compared}
                      for r in rows if r.left_id in titles and r.right_id in titles]
    result["result"] = {**payload, "candidates": candidates, "candidate_count": total,
                        "page": page, "page_size": PAGE_SIZE}
    return result


def enqueue_review(user_id, role):
    with connection() as redis, redis.lock(job_id(user_id) + ":lock", timeout=15, blocking_timeout=3):
        try:
            old = Job.fetch(job_id(user_id), connection=redis)
            status = old.get_status(refresh=True)
            status = getattr(status, "value", status)
            if len(old.args) >= 2 and old.args[1] == role and status in ("queued", "started", "deferred", "scheduled"):
                return {"status": status}
            if status == "started":
                raise RuntimeError("Previous review is still running")
            if status == "queued":
                Queue(QUEUE, connection=redis).remove(old.id)
            elif status in ("deferred", "scheduled"):
                raise RuntimeError("Previous review is still pending")
            old.delete()
        except NoSuchJobError:
            pass
        Queue(QUEUE, connection=redis).enqueue(
            "app.services.visual_review_jobs.run_review", str(user_id), role, str(uuid.uuid4()),
            job_id=job_id(user_id), job_timeout=86400, result_ttl=30*86400, failure_ttl=86400)
    return {"status": "queued"}


def _bands(fp):
    """Compact hash bands for approximate candidate retrieval across adjacent samples."""
    for index, frame in enumerate(fp.frames):
        if frame.dhash is None:
            continue
        value = int(frame.dhash, 16)
        for band in range(4):
            yield (index, band, (value >> (16 * band)) & 65535)


def _candidate_keys(fp):
    for index, band, value in _bands(fp):
        for nearby in range(max(0, index - 1), index + 2):
            yield nearby, band, value


def _save_matches(rows):
    if not rows:
        return
    with SyncSessionLocal() as db:
        db.execute(insert(VisualReviewMatch).values(rows).on_conflict_do_nothing())
        db.commit()


def run_review(user_id, role, scan_id=None):
    """Index every visible ready generation; reuse verified fingerprints on later runs."""
    scan_id = uuid.UUID(scan_id) if scan_id else uuid.uuid4()
    job = get_current_job()
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("FFmpeg unavailable")
    uid = uuid.UUID(user_id)
    with SyncSessionLocal() as db:
        user = db.get(User, uid)
        if (not user or not user.is_active or user.role not in (UserRole.OWNER, UserRole.ADMIN)
                or user.role.value != role):
            raise PermissionError("Review permission revoked")
        filters = _visible_filters(uid, role) + [Video.active_generation_id.is_not(None)]
        total = db.scalar(select(func.count()).select_from(Video).where(*filters)) or 0
    if job:
        job.meta.update(total=total, progress=0, phase="indexing")
        job.save_meta()
    root = Path(settings.STORAGE_VIDEOS_PATH).resolve()
    bands, indexed, generations = defaultdict(set), {}, {}
    skipped, progress, matches, last = 0, 0, 0, None
    pending = []
    while True:
        with SyncSessionLocal() as db:
            q = select(Video.id, Video.title, Video.active_generation_id).where(*filters).order_by(Video.id).limit(BATCH_SIZE)
            if last is not None:
                q = q.where(Video.id > last)
            rows = db.execute(q).all()
            cached = {r.video_id: (r.generation_id, r.version, r.fingerprint) for r in
                db.scalars(select(VisualFingerprintRecord).where(
                    VisualFingerprintRecord.video_id.in_([r.id for r in rows])))} if rows else {}
        if not rows:
            break
        for vid, title, generation in rows:
            last = vid
            progress += 1
            try:
                item = cached.get(vid)
                fp = None
                if item and item[0] == generation and item[1] == VERSION:
                    data = item[2]
                    fp = VisualFingerprint(float(data["duration"]),
                        tuple(Frame(**frame) for frame in data["frames"]), VERSION)
                if fp is None:
                    path = (root / str(vid) / "generations" / str(generation) / "master.m3u8").resolve()
                    if not path.is_relative_to(root):
                        raise ValueError("Unsafe path")
                    fp = fingerprint_file(path, ffmpeg, ffprobe)
                    values = {"video_id": vid, "generation_id": generation, "version": VERSION,
                              "fingerprint": fp.to_dict()}
                    with SyncSessionLocal() as db:
                        stmt = insert(VisualFingerprintRecord).values(**values)
                        db.execute(stmt.on_conflict_do_update(index_elements=["video_id"],
                            set_={"generation_id": generation, "version": VERSION,
                                  "fingerprint": fp.to_dict(), "indexed_at": func.now()}))
                        db.commit()
                possible = set()
                for key in _candidate_keys(fp):
                    possible.update(bands.get(key, ()))
                for other in possible:
                    other_fp = indexed[other]
                    evidence = compare_fingerprints(other_fp, fp)
                    if evidence["candidate"]:
                        left, right = sorted((other, vid))
                        pair_generations = {other: generations[other], vid: generation}
                        pending.append({"scan_id": scan_id, "left_id": left, "right_id": right,
                            "left_generation_id": pair_generations[left], "right_generation_id": pair_generations[right],
                            **{k: evidence[k] for k in ("similarity", "matched", "compared")}})
                        matches += 1
                        if len(pending) >= BATCH_SIZE:
                            _save_matches(pending)
                            pending.clear()
                indexed[vid] = fp
                generations[vid] = generation
                for key in _bands(fp):
                    bands[key].add(vid)
                if len(pending) >= BATCH_SIZE:
                    _save_matches(pending)
                    pending.clear()
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                skipped += 1
            if job and (progress % 10 == 0 or progress == total):
                job.meta["progress"] = progress
                job.save_meta()
    _save_matches(pending)
    return {"scan_id": str(scan_id), "indexed": len(indexed), "skipped": skipped,
            "total": total, "candidate_count": matches}
