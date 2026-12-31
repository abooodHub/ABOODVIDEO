"""Read-only validation helpers for interrupted Studio packages."""
from pathlib import Path


def package_file(root: Path, name: str) -> Path | None:
    """Resolve a manifest entry within its package, rejecting traversal."""
    if not name:
        return None
    relative = Path(str(name).replace('\\', '/'))
    root = root.resolve()
    candidate = (root / relative).resolve()
    if relative.is_absolute() or '..' in relative.parts or root not in candidate.parents:
        return None
    return candidate if candidate.is_file() else None


def valid_manifest_files(root: Path, files: list) -> bool:
    if not isinstance(files, list) or not files:
        return False
    try:
        for item in files:
            candidate = package_file(root, item.get('path', ''))
            if candidate is None or candidate.stat().st_size != int(item.get('size_bytes') or 0):
                return False
        return True
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def valid_playlists(root: Path, renditions: list) -> bool:
    if not isinstance(renditions, list) or not renditions:
        return False
    try:
        for rendition in renditions:
            path = package_file(root, rendition.get('playlist_path', ''))
            if path is None or '#EXT-X-ENDLIST' not in path.read_text(encoding='utf-8', errors='ignore'):
                return False
        return True
    except (OSError, ValueError, TypeError, AttributeError):
        return False
