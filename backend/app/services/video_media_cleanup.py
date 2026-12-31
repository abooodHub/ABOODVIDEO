"""Remove local media belonging to one permanently deleted video."""
from pathlib import Path
import shutil
from uuid import UUID


def owned_media_paths(video_id: UUID, source_path: str | None, *, videos_root: Path,
                      uploads_root: Path, storage_root: Path) -> tuple[Path, Path | None]:
    video_id = UUID(str(video_id))
    videos_root = videos_root.resolve()
    uploads_root = uploads_root.resolve()
    video_dir = videos_root / str(video_id)
    if video_dir.resolve() != video_dir:
        raise ValueError("Video directory is a symbolic link")
    source = None
    if source_path:
        raw = Path(source_path)
        source = raw if raw.is_absolute() else storage_root / raw
        # Reject symlinks and traversal before using any stored path.
        if source.resolve() != source:
            raise ValueError("Source path is not a canonical local path")
        upload_dir = uploads_root / str(video_id)
        if not (source.is_relative_to(video_dir) or
                (source.parent == upload_dir and source.stem == "source")):
            raise ValueError("Source path is not owned by this video")
        if source == video_dir or (source.exists() and not source.is_file()):
            raise ValueError("Source path is not a file")
    return video_dir, source


def remove_local_media(video_id: UUID, source_path: str | None, *, videos_root: Path,
                       uploads_root: Path, storage_root: Path) -> None:
    directory, source = owned_media_paths(
        video_id, source_path, videos_root=videos_root, uploads_root=uploads_root,
        storage_root=storage_root,
    )
    if not videos_root.is_dir() or not storage_root.is_dir():
        raise OSError("Local media storage is unavailable")
    if source and not source.is_relative_to(directory):
        source.unlink(missing_ok=True)
        try:
            source.parent.rmdir()
        except (FileNotFoundError, OSError):
            pass  # Other files may still be present in the upload directory.
    if directory.exists():
        shutil.rmtree(directory)
