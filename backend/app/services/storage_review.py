"""Read-only inventory of local video directories without a video record."""
import os
from pathlib import Path
from uuid import UUID


def directory_usage(directory: Path) -> dict:
    """Count regular files without following links. Report incomplete scans."""
    size = allocated = count = 0
    complete = True
    latest = 0.0
    stack = [directory]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            complete = False
                            continue
                        stat = entry.stat(follow_symlinks=False)
                        latest = max(latest, stat.st_mtime)
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            size += stat.st_size
                            allocated += getattr(stat, "st_blocks", 0) * 512 if hasattr(stat, "st_blocks") else stat.st_size
                            count += 1
                        else:
                            complete = False
                    except OSError:
                        complete = False
        except OSError:
            complete = False
    return {"size_bytes": size, "allocated_bytes_estimate": allocated,
            "file_count": count, "latest_modified": latest or None, "complete": complete}


def review_orphan_videos(root: Path, known_ids: set[str], *, offset: int = 0, limit: int = 25) -> dict:
    """Inspect only canonical UUID directories. Results are candidates for review."""
    candidates = []
    complete = True
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                try:
                    identity = str(UUID(entry.name))
                except ValueError:
                    continue
                if identity != entry.name or identity in known_ids:
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False) and not entry.is_symlink():
                        candidates.append(identity)
                except OSError:
                    complete = False
    except OSError:
        complete = False
    candidates.sort()
    items = []
    for identity in candidates[offset:offset + limit]:
        usage = directory_usage(root / identity)
        complete = complete and usage["complete"]
        items.append({"video_id": identity, **usage})
    return {"items": items, "total": len(candidates), "offset": offset,
            "limit": limit, "complete": complete}
