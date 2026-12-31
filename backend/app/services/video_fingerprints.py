"""Exact, server-verified fingerprints and read-only duplicate review."""
import hashlib
from collections.abc import Iterable

from sqlalchemy import func, select

from app.models.video import Video, VideoStatus


def segment_bundle_fingerprint(files: Iterable[tuple[str, str]]) -> str | None:
    """Hash verified segment paths and digests. Different encodes remain distinct."""
    records = sorted((path.replace("\\", "/"), digest.lower()) for path, digest in files
                     if path.lower().endswith((".ts", ".m4s", ".mp4")))
    if not records:
        return None
    payload = "".join(f"{path}:{digest}\n" for path, digest in records)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def duplicate_groups(db, owner_id=None, page=1, limit=25):
    """Group exact fingerprints inside the caller's authorized video scope."""
    eligible = [
        Video.trashed_at.is_(None),
        Video.status.in_([VideoStatus.UPLOADED, VideoStatus.PROCESSING, VideoStatus.READY]),
    ]
    if owner_id is not None:
        eligible.append(Video.user_id == owner_id)
    filters = [*eligible, Video.source_sha256.is_not(None), Video.source_fingerprint_kind.is_not(None)]
    unindexed = await db.scalar(select(func.count()).select_from(Video).where(
        *eligible, (Video.source_sha256.is_(None) | Video.source_fingerprint_kind.is_(None))))
    kind, digest = Video.source_fingerprint_kind, Video.source_sha256
    groups = (select(kind.label("kind"), digest.label("digest"), func.count().label("count"))
              .where(*filters).group_by(kind, digest).having(func.count() > 1).subquery())
    total = await db.scalar(select(func.count()).select_from(groups))
    rows = (await db.execute(select(groups).order_by(
        groups.c["count"].desc(), groups.c.kind, groups.c.digest
    ).offset((page - 1) * limit).limit(limit))).all()
    result = []
    for row in rows:
        videos = (await db.execute(select(Video.id, Video.title, Video.status, Video.created_at)
                  .where(*filters, kind == row.kind, digest == row.digest)
                  .order_by(Video.created_at.desc(), Video.id).limit(100))).all()
        result.append({"kind": row.kind, "fingerprint": row.digest[:12], "count": row.count,
                       "videos": [{"id": str(v.id), "title": v.title,
                                   "status": v.status.value, "created_at": v.created_at.isoformat()}
                                  for v in videos]})
    return {"items": result, "total": total or 0, "unindexed": unindexed or 0,
            "page": page, "limit": limit}
