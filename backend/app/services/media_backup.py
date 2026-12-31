"""Owner-only, read-only export of managed local media for resumable backups."""
import hashlib
import re
from pathlib import Path, PurePosixPath

from app.core.config import settings
from app.services import hls_crypto
from app.services.quality_settings import QUALITY_ORDER

MEDIA_EXT = {'.m3u8', '.ts', '.m4s', '.mp4', '.aac', '.m4a', '.vtt'}


def safe_file(path, root):
    path, root = Path(path), Path(root).resolve()
    if not path.is_absolute():
        path = root / path
    # Reject symlinks anywhere below the managed root.
    if not path.is_relative_to(root) or path.resolve() != path or not path.is_file():
        return None
    return path


def generation_file(video, name):
    parts = PurePosixPath(name).parts
    if not video.active_generation_id or not parts or len(parts) > 2 or any(
            not re.fullmatch(r'[A-Za-z0-9_.-]+', p) or p in ('.', '..') for p in parts):
        return None
    if len(parts) == 2 and parts[0] not in QUALITY_ORDER:
        return None
    if len(parts) == 1 and parts[0] not in ('master.m3u8', hls_crypto.ENCRYPTION_META_FILENAME):
        return None
    if len(parts) == 2 and Path(parts[1]).suffix.lower() not in MEDIA_EXT:
        return None
    root = Path(settings.STORAGE_VIDEOS_PATH).resolve() / str(video.id) / 'generations' / str(video.active_generation_id)
    return safe_file(root.joinpath(*parts), root)


def recorded_file(raw, roots):
    if not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = Path(settings.STORAGE_BASE_PATH).resolve() / path
    for root in roots:
        found = safe_file(path, root)
        if found:
            return found
    return None


def source_file(video):
    return recorded_file(video.source_path, [Path(settings.STORAGE_UPLOADS_PATH) / str(video.id),
        Path(settings.STORAGE_VIDEOS_PATH) / str(video.id)])


def subtitle_file(video, subtitle, kind):
    if kind not in ('source', 'webvtt'):
        return None
    roots = [Path(settings.STORAGE_VIDEOS_PATH) / str(video.id) / 'subtitles',
             Path(settings.STORAGE_BASE_PATH) / 'subtitles']
    path = recorded_file(subtitle.source_path if kind == 'source' else subtitle.webvtt_path, roots)
    # Legacy shared subtitle files must belong to this record.
    if path and path.parent == roots[1].resolve() and str(subtitle.id) not in path.name:
        return None
    return path


def file_info(name, path):
    stat = path.stat()
    version = hashlib.sha256(f'{name}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
    return {'name': name, 'bytes': stat.st_size, 'version': version}


def inventory(video, subtitles):
    files, missing = [], []
    def add(name, path):
        if path:
            files.append(file_info(name, path))
        else:
            missing.append(name)
    if video.active_generation_id:
        root = Path(settings.STORAGE_VIDEOS_PATH).resolve() / str(video.id) / 'generations' / str(video.active_generation_id)
        if root.is_dir() and root.resolve() == root:
            for path in sorted(root.iterdir()):
                if path.is_dir() and not path.is_symlink() and path.name in QUALITY_ORDER:
                    for child in sorted(path.iterdir()):
                        name = path.name + '/' + child.name
                        found = generation_file(video, name)
                        if found:
                            add('generation/' + name, found)
                else:
                    found = generation_file(video, path.name)
                    if found:
                        add('generation/' + path.name, found)
            if hls_crypto.generation_is_encrypted(video.id, video.active_generation_id):
                key = hls_crypto.key_file_path(video.id, video.active_generation_id)
                add('private/hls.key', safe_file(key, hls_crypto.keys_root()))
        else:
            missing.append('generation')
    else:
        missing.append('generation')
    if video.source_path:
        add('source', source_file(video))
    for sub in subtitles:
        add(f'subtitles/{sub.id}/source', subtitle_file(video, sub, 'source'))
        if sub.webvtt_path:
            add(f'subtitles/{sub.id}/webvtt', subtitle_file(video, sub, 'webvtt'))
    return {'files': files, 'missing': missing, 'bytes': sum(f['bytes'] for f in files),
            'source_filename': video.source_filename,
            'subtitles': [{'id': str(s.id), 'language_code': s.language_code, 'language_name': s.language_name,
                           'label': s.label, 'format': s.format, 'is_default': s.is_default,
                           'is_forced': s.is_forced} for s in subtitles]}


def resolve_file(video, name, subtitles):
    if name.startswith('generation/'):
        return generation_file(video, name[len('generation/'):])
    if name == 'source':
        return source_file(video)
    if name == 'private/hls.key' and video.active_generation_id:
        return safe_file(hls_crypto.key_file_path(video.id, video.active_generation_id), hls_crypto.keys_root())
    parts = name.split('/')
    if len(parts) == 3 and parts[0] == 'subtitles':
        for sub in subtitles:
            if str(sub.id) == parts[1]:
                return subtitle_file(video, sub, parts[2])
    return None


def checksum(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()
