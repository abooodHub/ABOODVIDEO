"""Restore an explicitly identified missing ASS track without replacing existing files."""
import os
import tempfile
from pathlib import Path

from app.core.config import settings
from app.services.subtitles import decode_subtitle_bytes
from app.services.media_backup import subtitle_file

MAX_SIZE = 10 * 1024 * 1024


def validate_ass(data):
    if not data or len(data) > MAX_SIZE:
        raise ValueError('حجم ملف الترجمة غير صالح')
    text = decode_subtitle_bytes(data)
    if ('[Script Info]' not in text or '[Events]' not in text
            or not any(line.lstrip().startswith('Dialogue:') for line in text.splitlines())):
        raise ValueError('ملف ASS غير صالح أو لا يحتوي على حوارات')


def restore_source(video, subtitle, data):
    if subtitle.format.lower() not in ('ass', 'ssa'):
        raise ValueError('الاستعادة تدعم ASS وSSA')
    validate_ass(data)
    if subtitle_file(video, subtitle, 'source'):
        raise ValueError('ملف الترجمة موجود بالفعل')
    root = Path(settings.STORAGE_VIDEOS_PATH).resolve() / str(video.id) / 'subtitles'
    root.mkdir(parents=True, exist_ok=True)
    if root.resolve() != root:
        raise ValueError('مسار الترجمة غير صالح')
    target = root / f'{subtitle.id}_source.{subtitle.format.lower()}'
    fd, temporary = tempfile.mkstemp(prefix='.restore-', dir=root)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data); out.flush(); os.fsync(out.fileno())
        os.link(temporary, target)  # Never replace an existing file.
    finally:
        os.unlink(temporary)
    return target, f'videos/{video.id}/subtitles/{target.name}'
