"""Read the private, pre-indexed subtitle font library."""
import json
import re
from functools import lru_cache
from pathlib import Path

from app.core.config import settings

DIGEST = re.compile(r"^[0-9a-f]{64}$")


def normalize(name):
    return " ".join(str(name).strip().lstrip("@").casefold().split())


@lru_cache(maxsize=2)
def _index(root, stamp):
    entries = json.loads((Path(root) / "manifest.json").read_text(encoding="utf8"))
    aliases = {}
    for digest, entry in entries.items():
        if not DIGEST.fullmatch(digest) or entry.get("extension") not in (".ttf", ".otf"):
            continue
        for name in entry.get("aliases", []):
            aliases.setdefault(normalize(name), set()).add(digest)
    return entries, aliases


def index():
    root = Path(settings.SUBTITLE_FONT_LIBRARY_PATH)
    try:
        stat = (root / "manifest.json").stat()
        return _index(str(root), (stat.st_mtime_ns, stat.st_size))
    except (OSError, ValueError, TypeError):
        return {}, {}


def lookup(names):
    entries, aliases = index()
    result = {}
    for name in names[:64]:
        for digest in sorted(aliases.get(normalize(name), ())):
            entry = entries.get(digest)
            if entry and len(result) < 128:
                result[digest] = {"id": digest, "family": entry["family"], "aliases": entry["aliases"]}
    return list(result.values())


def font_path(digest):
    if not DIGEST.fullmatch(digest):
        return None
    entries, _ = index()
    entry = entries.get(digest)
    if not entry or entry.get("extension") not in (".ttf", ".otf"):
        return None
    path = Path(settings.SUBTITLE_FONT_LIBRARY_PATH) / "files" / (digest + entry["extension"])
    return path if path.is_file() else None
