"""Read-only checks of managed local HLS playlists and their segment files."""
import re
import math
from pathlib import Path
from uuid import UUID

from app.core.config import settings
from app.services.quality_settings import QUALITY_ORDER

SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:ts|m4s|mp4|aac|m4a)", re.I)


def valid_vod_sequence(lines):
    """Check EXTINF/segment pairing and finite positive durations for a VOD."""
    waiting, seen = False, set()
    for line in lines[1:]:
        if line.startswith("#EXTINF:"):
            if waiting:
                return False
            try:
                duration = float(line.split(":", 1)[1].split(",", 1)[0])
            except ValueError:
                return False
            if not math.isfinite(duration) or duration <= 0:
                return False
            waiting = True
        elif not line.startswith("#"):
            if not waiting or line in seen:
                return False
            seen.add(line)
            waiting = False
    return bool(seen) and not waiting


def inspect_quality(video_id, generation_id, quality, playlist, *, deep=False):
    if not generation_id or quality not in QUALITY_ORDER:
        return {"status": "unknown", "reason": "unsupported_generation"}
    try:
        video_id, generation_id = UUID(str(video_id)), UUID(str(generation_id))
        relative = f"generations/{generation_id}/{quality}/index.m3u8"
        if (playlist or "").replace("\\", "/").lstrip("/") not in (
                relative, f"videos/{video_id}/{relative}"):
            return {"status": "unknown", "reason": "unmanaged_path"}
        root = Path(settings.STORAGE_VIDEOS_PATH).resolve()
        index = root / str(video_id) / "generations" / str(generation_id) / quality / "index.m3u8"
        if index.resolve() != index:
            return {"status": "unknown", "reason": "unmanaged_path"}
        if not index.is_file():
            return {"status": "missing", "reason": "playlist_missing"}
        if index.stat().st_size > 1024**2:
            return {"status": "unknown", "reason": "playlist_too_large"}
        lines = [line.strip() for line in index.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        if not lines or lines[0] != "#EXTM3U" or "#EXT-X-ENDLIST" not in lines:
            return {"status": "invalid", "reason": "incomplete_playlist"}
        if deep and not valid_vod_sequence(lines):
            return {"status": "invalid", "reason": "invalid_segment_sequence"}
        segments = [line for line in lines if not line.startswith("#")]
        if not segments or len(segments) > settings.MAX_SEGMENTS:
            return {"status": "invalid", "reason": "segment_count"}
        for name in segments:
            if not SEGMENT.fullmatch(name):
                return {"status": "unknown", "reason": "unsupported_segment"}
            segment = index.parent / name
            if segment.is_symlink() or not segment.is_file() or segment.stat().st_size == 0:
                return {"status": "missing", "reason": "segment_missing"}
        # Normal scans sample three headers; deep scans read every header.
        # Neither mode establishes that every frame decodes correctly.
        sample = segments if deep else {segments[0], segments[len(segments) // 2], segments[-1]}
        from app.services import hls_crypto
        metadata = index.parent.parent / hls_crypto.ENCRYPTION_META_FILENAME
        key = hls_crypto.get_generation_key(video_id, generation_id) if metadata.exists() else None
        if metadata.exists() and key is None:
            return {"status": "unknown", "reason": "encrypted_key_unavailable"}
        # Managed generations can be checked locally using their generation key.
        # Other encrypted playlists require a provider-specific verifier.
        encrypted = any(line.startswith("#EXT-X-KEY:") and "METHOD=NONE" not in line for line in lines)
        if encrypted and key is None:
            return {"status": "unknown", "reason": "encrypted_segments"}
        sequence = {name: i for i, name in enumerate(segments)}
        for name in sample:
            segment = index.parent / name
            if key is not None:
                # Managed AES-128 segments use the media sequence as the IV.
                # Inspect only a short header in memory.
                from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
                if segment.stat().st_size % 16:
                    return {"status": "invalid", "reason": "segment_invalid"}
                with segment.open("rb") as stream:
                    ciphertext = stream.read(384)
                decryptor = Cipher(algorithms.AES(key), modes.CBC(sequence[name].to_bytes(16, "big"))).decryptor()
                header = decryptor.update(ciphertext) + decryptor.finalize()
                if segment.suffix.lower() != ".ts" or not header or header[0] != 0x47 or (
                        len(header) >= 189 and header[188] != 0x47):
                    return {"status": "invalid", "reason": "segment_invalid"}
                continue
            if segment.suffix.lower() == ".ts":
                with segment.open("rb") as stream:
                    header = stream.read(377)
                if deep and not header.startswith(b"ID3") and segment.stat().st_size % 188:
                    return {"status": "invalid", "reason": "segment_invalid"}
                if not header.startswith(b"ID3") and (
                    not header or header[0] != 0x47 or
                    (len(header) >= 189 and header[188] != 0x47)):
                    return {"status": "invalid", "reason": "segment_invalid"}
            elif segment.suffix.lower() in (".m4s", ".mp4"):
                with segment.open("rb") as stream:
                    header = stream.read(8)
                if len(header) < 8 or header[4:8] not in (b"styp", b"moof", b"sidx", b"ftyp", b"mdat", b"emsg"):
                    return {"status": "invalid", "reason": "segment_invalid"}
        return {"status": "ok", "segments": len(segments), "headers_checked": len(sample)}
    except (OSError, ValueError, UnicodeError):
        return {"status": "unknown", "reason": "read_error"}


def inspect_subtitle(video_id, source, webvtt, format, playable, *, deep=False):
    """Check managed subtitle files without returning their contents or paths."""
    try:
        base = Path(settings.STORAGE_BASE_PATH).resolve()
        root = Path(settings.STORAGE_VIDEOS_PATH).resolve() / str(UUID(str(video_id)))
        for value, kind in ((source, "source"), (webvtt, "webvtt")):
            if not value:
                if kind == "source" or (playable and format.lower() in ("srt", "vtt") and kind == "webvtt"):
                    return {"status": "missing", "reason": "subtitle_missing"}
                continue
            raw = Path(value)
            path = raw if raw.is_absolute() else base / raw
            legacy = base / "subtitles"
            allowed_legacy = path.parent == legacy and path.name not in ("", ".", "..")
            if path.resolve() != path or not (path.is_relative_to(root) or allowed_legacy):
                return {"status": "unknown", "reason": "unmanaged_path"}
            if not path.is_file() or path.stat().st_size == 0:
                return {"status": "missing", "reason": "subtitle_missing"}
            if kind == "webvtt":
                with path.open("rb") as stream:
                    if not stream.read(16).lstrip(b"\xef\xbb\xbf").startswith(b"WEBVTT"):
                        return {"status": "invalid", "reason": "subtitle_invalid"}
            if deep and kind == "source" and format.lower() in ("ass", "ssa"):
                from app.services.subtitle_repair import validate_ass
                if path.stat().st_size > 10 * 1024 * 1024:
                    return {"status": "unknown", "reason": "subtitle_too_large"}
                try:
                    validate_ass(path.read_bytes())
                except (ValueError, UnicodeError):
                    return {"status": "invalid", "reason": "subtitle_invalid"}
        return {"status": "ok"}
    except (OSError, ValueError, AttributeError):
        return {"status": "unknown", "reason": "read_error"}


async def scan_page(db, after=None, limit=10, user=None, *, deep=False):
    import asyncio
    from sqlalchemy import select
    from app.models.video import Video, VideoRendition, VideoSubtitle, VideoStatus
    from app.models.storage import StorageReplica
    from app.security.ownership import owner_scope
    query = select(Video).where(Video.trashed_at.is_(None), Video.status == VideoStatus.READY).order_by(Video.id).limit(limit + 1)
    if after:
        query = query.where(Video.id > after)
    if user is not None and owner_scope(user) is not None:
        query = query.where(Video.user_id == user.id)
    videos = (await db.scalars(query)).all()
    more, videos = len(videos) > limit, videos[:limit]
    ids = [v.id for v in videos]
    rows = (await db.scalars(select(VideoRendition).where(VideoRendition.video_id.in_(ids),
        VideoRendition.is_ready.is_(True)))).all() if ids else []
    subtitles = (await db.scalars(select(VideoSubtitle).where(VideoSubtitle.video_id.in_(ids)))).all() if ids else []
    replicas = set((await db.scalars(select(StorageReplica.video_id).where(StorageReplica.video_id.in_(ids)))).all()) if ids else set()
    by_id = {v.id: v for v in videos}
    def inspect():
        issues, counts = [], {"ok": 0, "missing": 0, "invalid": 0, "unknown": 0}
        with_quality = {row.video_id for row in rows}
        for video in videos:
            if video.id not in with_quality:
                status = "unknown" if video.id in replicas else "missing"
                reason = "external_storage" if video.id in replicas else "no_ready_quality"
                counts[status] += 1
                issues.append({"video_id": str(video.id), "title": video.title, "quality": None,
                    "kind": "quality", "status": status, "reason": reason,
                    "recommendation": "راجع مخرجات التحويل وحالة الجودات قبل إعادة المعالجة"})
        for row, kind in [(r, "quality") for r in rows] + [(s, "subtitle") for s in subtitles]:
            video = by_id[row.video_id]
            if video.id in replicas:
                result = {"status": "unknown", "reason": "external_storage"}
            elif kind == "quality":
                result = inspect_quality(video.id, video.active_generation_id, row.quality_label, row.playlist_path, deep=deep)
            else:
                result = inspect_subtitle(video.id, row.source_path, row.webvtt_path, row.format, row.is_playable, deep=deep)
            counts[result["status"]] += 1
            if result["status"] != "ok":
                label = row.quality_label if kind == "quality" else row.language_code
                reason = result.get("reason")
                recommendation = (
                    "مراجعة التخزين الخارجي وإعادة الفحص من مزوده" if reason == "external_storage" else
                    "أعد رفع ملف الترجمة من صفحة الفيديو" if kind == "subtitle" else
                    "راجع ملفات الجودة أو استعدها من جهازك" if result["status"] == "missing" else
                    "راجع مخرجات التحويل وأعد المعالجة عند الحاجة" if result["status"] == "invalid" else
                    "راجع مسار التخزين وصلاحية القراءة ثم أعد الفحص"
                )
                issues.append({"video_id": str(video.id), "title": video.title, "quality": label,
                               **({"subtitle_id": str(row.id), "format": row.format} if kind == "subtitle" else {}),
                               "kind": kind, "recommendation": recommendation, **result})
        return issues, counts
    issues, counts = await asyncio.to_thread(inspect)
    return {"videos": len(videos), "video_ids": [str(v.id) for v in videos], "counts": counts, "issues": issues,
            "next": str(videos[-1].id) if more else None}
