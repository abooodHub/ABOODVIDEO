"""Read-only deployment preflight. Run inside the configured backend container.

Exit 0 when no live work is observed, 3 when busy, and 2 on errors. This is a
point-in-time check. It does not prevent new work from starting after the check.
"""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import UUID


def restore_sessions(root: Path):
    """Count open managed restore sessions. Unreadable metadata fails the check."""
    if not root.exists():
        return 0
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid restore session directory")
    count = 0
    for directory in root.iterdir():
        try:
            if str(UUID(directory.name)) != directory.name:
                continue
        except ValueError:
            continue
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Invalid restore session")
        meta = directory / "session.json"
        if not meta.exists():
            continue
        if meta.is_symlink() or meta.stat().st_size > 65536:
            raise ValueError("Invalid restore metadata")
        state = json.loads(meta.read_text(encoding="utf-8"))["state"]
        if state not in ("uploading", "finalizing", "complete"):
            raise ValueError("Unknown restore state")
        count += state != "complete"
    return count


def result_code(counts):
    return 3 if any(counts.values()) else 0


async def active_work():
    from sqlalchemy import and_, func, or_, select
    from app.core.database import AsyncSessionLocal
    from app.core.config import settings
    from app.models.upload import UploadSession, UploadSessionStatus
    from app.models.package import PackageUploadSession, PackageSessionStatus
    from app.models.video import TranscodeJob, TranscodeJobStatus

    now = datetime.now(timezone.utc)
    queries = {
        "uploads": select(func.count()).select_from(UploadSession).where(
            UploadSession.status.in_([UploadSessionStatus.INITIATED, UploadSessionStatus.UPLOADING,
                                      UploadSessionStatus.PAUSED]), UploadSession.expires_at > now),
        "studio_packages": select(func.count()).select_from(PackageUploadSession).where(or_(
            and_(PackageUploadSession.status.in_([PackageSessionStatus.INITIALIZED.value,
                PackageSessionStatus.UPLOADING.value]), PackageUploadSession.expires_at > now),
            PackageUploadSession.status.in_([PackageSessionStatus.UPLOADED.value,
                PackageSessionStatus.QUEUED_FOR_VERIFICATION.value, PackageSessionStatus.VERIFYING.value,
                PackageSessionStatus.PROMOTING.value]))),
        "processing": select(func.count()).select_from(TranscodeJob).where(
            TranscodeJob.status.in_([TranscodeJobStatus.QUEUED, TranscodeJobStatus.PROBING,
                                    TranscodeJobStatus.PROCESSING, TranscodeJobStatus.VERIFYING])),
    }
    async with AsyncSessionLocal() as db:
        counts = {name: int(await db.scalar(query) or 0) for name, query in queries.items()}
    counts["quality_restores"] = await asyncio.to_thread(
        restore_sessions, Path(settings.STORAGE_TEMP_PATH) / "quality-restore-sessions")
    return counts


async def main():
    try:
        counts = await active_work()
    except Exception as exc:
        print(json.dumps({"state": "unknown", "error": type(exc).__name__}))
        return 2
    code = result_code(counts)
    print(json.dumps({"state": "busy" if code else "idle", "counts": counts}))
    return code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
