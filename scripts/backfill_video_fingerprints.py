"""Index legacy local source files. Dry-run by default; never alters media."""
import argparse
import asyncio
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select, update
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.video import Video, VideoStatus
from app.services.rendition_checkpoint import compute_source_sha256

MEDIA_SUFFIXES = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts"}


def safe_source(raw: str, roots: list[Path]) -> Path | None:
    """Resolve symlinks and allow only regular media files under storage roots."""
    try:
        path = Path(raw)
        candidates = [path] if path.is_absolute() else [root / path for root in roots]
        for candidate in candidates:
            resolved = candidate.resolve()
            if (any(resolved.is_relative_to(root.resolve()) for root in roots)
                    and resolved.suffix.lower() in MEDIA_SUFFIXES and resolved.is_file()):
                return resolved
    except (OSError, ValueError, RuntimeError):
        pass
    return None


async def run(args):
    roots = [Path(settings.STORAGE_BASE_PATH), Path(settings.STORAGE_UPLOADS_PATH),
             Path(settings.STORAGE_VIDEOS_PATH)]
    count = skipped = 0
    async with AsyncSessionLocal() as db:
        stmt = select(Video.id, Video.source_path).where(
            Video.source_sha256.is_(None), Video.source_path.is_not(None),
            Video.trashed_at.is_(None),
            Video.status.in_([VideoStatus.READY, VideoStatus.UPLOADED, VideoStatus.PROCESSING]),
        ).order_by(Video.id).limit(args.limit)
        if args.after:
            stmt = stmt.where(Video.id > args.after)
        rows = (await db.execute(stmt)).all()
        for video_id, source in rows:
            path = safe_source(source, roots)
            if path is None:
                skipped += 1
                continue
            try:
                before = path.stat()
                digest = await asyncio.to_thread(compute_source_sha256, path)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    skipped += 1
                    continue
                if args.apply:
                    await db.execute(update(Video).where(
                        Video.id == video_id, Video.source_path == source,
                        Video.source_sha256.is_(None), Video.trashed_at.is_(None),
                    ).values(source_sha256=digest, source_fingerprint_kind="file_sha256"))
                count += 1
            except OSError:
                skipped += 1
        if args.apply:
            await db.commit()
        else:
            await db.rollback()
    print(f"mode={'apply' if args.apply else 'dry-run'} indexed={count} skipped={skipped}")
    if rows:
        print(f"next --after {rows[-1].id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Save fingerprints to the configured database")
    parser.add_argument("--limit", type=int, choices=range(1, 1001), default=100)
    parser.add_argument("--after", type=uuid.UUID, help="Continue after the last video ID")
    asyncio.run(run(parser.parse_args()))
