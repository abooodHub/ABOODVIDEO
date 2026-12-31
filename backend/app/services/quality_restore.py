"""Restore one deleted HLS rendition from a local ZIP without replacing a video."""
import json
import math
import re
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from app.core.config import settings
from app.services.transcoder import derive_rfc6381_codecs

MAX_BYTES = 8 * 1024**3
SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*\.ts")


def generation_directory(video_id, generation_id):
    root = Path(settings.STORAGE_VIDEOS_PATH).resolve()
    directory = root / str(uuid.UUID(str(video_id))) / "generations" / str(uuid.UUID(str(generation_id)))
    if directory.resolve() != directory or not directory.is_dir():
        raise ValueError("مجلد الجيل الأصلي غير متاح")
    return directory


def master_variant(directory, quality):
    master = directory / "master.m3u8"
    if master.is_symlink() or not master.is_file() or master.stat().st_size > 1024**2:
        raise ValueError("قائمة التشغيل الأصلية غير متاحة")
    lines = master.read_text(encoding="utf-8-sig").splitlines()
    for i, line in enumerate(lines[:-1]):
        if line.startswith("#EXT-X-STREAM-INF:") and lines[i + 1].strip() == f"{quality}/index.m3u8":
            return line
    raise ValueError("الجودة غير موجودة في قائمة التشغيل الأصلية")


def unpack_variant(stream, destination: Path, *, duration: float, width: int, height: int, master: str):
    """Accept a flat VOD TS variant, optionally inside one folder."""
    with zipfile.ZipFile(stream) as archive:
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        if not 2 <= len(entries) <= settings.MAX_SEGMENTS + 1:
            raise ValueError("عدد ملفات الجودة غير صالح")
        paths = []
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if ("\\" in entry.filename or path.is_absolute() or ".." in path.parts
                    or len(path.parts) > 2 or entry.flag_bits & 1
                    or (entry.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("مسار غير صالح داخل الملف المضغوط")
            paths.append(path)
        if len(set(paths)) != len(paths) or len({p.parent for p in paths}) != 1:
            raise ValueError("ضع قائمة التشغيل والمقاطع في مجلد واحد")
        names = {p.name for p in paths}
        if "index.m3u8" not in names or any(n != "index.m3u8" and not SEGMENT.fullmatch(n) for n in names):
            raise ValueError("يجب أن يحتوي الملف على index.m3u8 ومقاطع TS فقط")
        if sum(e.file_size for e in entries) > MAX_BYTES:
            raise ValueError("حجم الجودة يتجاوز الحد المسموح")
        # The destination is on the video filesystem, which can differ from temp.
        if shutil.disk_usage(destination.parent).free < sum(e.file_size for e in entries) + settings.STORAGE_MIN_FREE_BYTES:
            raise ValueError("المساحة المتاحة غير كافية لاستعادة الجودة")
        index = entries[paths.index(next(p for p in paths if p.name == "index.m3u8"))]
        if index.file_size > 1024**2:
            raise ValueError("قائمة التشغيل كبيرة جدًا")
        text = archive.read(index).decode("utf-8-sig")
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines or lines[0] != "#EXTM3U" or lines[-1] != "#EXT-X-ENDLIST":
            raise ValueError("قائمة HLS غير مكتملة")
        segments, seconds, waiting = [], 0.0, False
        for line in lines[1:]:
            if line.startswith("#EXTINF:"):
                if waiting:
                    raise ValueError("مدة مقطع غير صالحة")
                value = float(line.split(":", 1)[1].split(",", 1)[0])
                if not math.isfinite(value) or value <= 0:
                    raise ValueError("مدة مقطع غير صالحة")
                seconds += value
                waiting = True
            elif line.startswith("#"):
                if not (line == "#EXT-X-ENDLIST" or line == "#EXT-X-INDEPENDENT-SEGMENTS"
                        or line == "#EXT-X-PLAYLIST-TYPE:VOD"
                        or re.fullmatch(r"#EXT-X-(VERSION|TARGETDURATION):\d+", line)
                        or line == "#EXT-X-MEDIA-SEQUENCE:0"):
                    raise ValueError("وسوم HLS غير مدعومة أو أن المقاطع مشفرة مسبقًا")
            else:
                if not waiting or not SEGMENT.fullmatch(line) or line not in names or line in segments:
                    raise ValueError("مرجع مقطع غير صالح")
                segments.append(line)
                waiting = False
        if waiting or set(segments) != names - {"index.m3u8"} or not segments:
            raise ValueError("المقاطع ناقصة أو توجد ملفات إضافية")
        if not math.isfinite(duration) or duration <= 0 or abs(seconds - duration) > max(2, duration * .02):
            raise ValueError("مدة الجودة لا تطابق مدة الحلقة")
        destination.mkdir()
        for entry, path in zip(entries, paths):
            with archive.open(entry) as src, (destination / path.name).open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
        for name in segments:
            segment = destination / name
            with segment.open("rb") as handle:
                header = handle.read(189)
            if segment.stat().st_size < 188 or segment.stat().st_size % 188 or not header or header[0] != 0x47:
                raise ValueError("أحد مقاطع TS غير صالح")
        audio_present = None
        for name in {segments[0], segments[len(segments) // 2], segments[-1]}:
            result = subprocess.run([
                "ffprobe", "-v", "error", "-protocol_whitelist", "file",
                "-show_entries", "stream=codec_type,codec_name,width,height", "-of", "json",
                str(destination / name),
            ], capture_output=True, check=True, timeout=30)
            streams = json.loads(result.stdout)["streams"]
            video = next((s for s in streams if s.get("codec_type") == "video"), {})
            audio = [s for s in streams if s.get("codec_type") == "audio"]
            if (video.get("codec_name") not in ("h264", "hevc") or
                    (video.get("width"), video.get("height")) != (width, height)
                    or any(s.get("codec_name") != "aac" for s in audio)):
                raise ValueError("دقة المقاطع لا تطابق الجودة الأصلية")
            if audio_present is not None and audio_present != bool(audio):
                raise ValueError("مسارات الصوت غير متسقة")
            audio_present = bool(audio)
        codecs = derive_rfc6381_codecs(destination / segments[0], has_audio=audio_present)
        match = re.search(r'CODECS="([^"]+)"', master)
        if match and codecs.replace(" ", "") != match.group(1).replace(" ", ""):
            raise ValueError("ترميز الجودة لا يطابق قائمة التشغيل الأصلية")
        # Write a canonical playlist with only validated local segment names.
        (destination / "index.m3u8").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return segments


def encrypt_segments(directory, segments, key):
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    for sequence, name in enumerate(segments):
        path = directory / name
        temp = directory / (name + ".encrypted")
        encryptor = Cipher(algorithms.AES(key), modes.CBC(sequence.to_bytes(16, "big"))).encryptor()
        padder = padding.PKCS7(128).padder()
        with path.open("rb") as src, temp.open("xb") as dst:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                dst.write(encryptor.update(padder.update(chunk)))
            dst.write(encryptor.update(padder.finalize()) + encryptor.finalize())
        temp.replace(path)
