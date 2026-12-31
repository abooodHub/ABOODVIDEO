"""Opt-in visual similarity evidence for local video review.

Fingerprints are approximate and must never authorize deletion or access.
"""
from dataclasses import asdict, dataclass
import json
import math
import re
from pathlib import Path, PurePosixPath
import statistics
import subprocess

VERSION = 1
SAMPLE_COUNT = 12
MEDIA_SUFFIXES = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts"}


@dataclass(frozen=True)
class Frame:
    position: float
    dhash: str | None


@dataclass(frozen=True)
class VisualFingerprint:
    duration: float
    frames: tuple[Frame, ...]
    version: int = VERSION

    def to_dict(self):
        return asdict(self)


def frame_hash(pixels: bytes) -> str | None:
    """Compute a 64-bit difference hash from a 9 by 8 grayscale frame."""
    if len(pixels) != 72:
        raise ValueError("Expected 72 grayscale pixels")
    if statistics.pstdev(pixels) < 8:
        return None
    bits = 0
    for row in range(8):
        for col in range(8):
            i = row * 9 + col
            bits = (bits << 1) | int(pixels[i] > pixels[i + 1])
    if not 6 <= bits.bit_count() <= 58:
        return None
    return f"{bits:016x}"


def local_playlist(path: Path) -> Path:
    """Resolve a local HLS variant with strictly local, unencrypted segments."""
    root = path.parent.resolve()
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].strip() != "#EXTM3U":
        raise ValueError("Invalid HLS playlist")
    if any(line.startswith("#EXT-X-STREAM-INF:") for line in lines):
        variants = []
        for index, line in enumerate(lines):
            if line.startswith("#EXT-X-STREAM-INF:") and index + 1 < len(lines):
                uri = lines[index + 1].strip()
                parts = PurePosixPath(uri).parts
                if (len(parts) == 2 and re.fullmatch(r"(?:[1-9][0-9]{2,3})p", parts[0])
                        and parts[1] == "index.m3u8"):
                    variants.append((int(parts[0][:-1]), uri))
        if not variants:
            raise ValueError("No supported local HLS variant")
        path = (root / min(variants)[1]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError("Unsafe HLS variant")
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].strip() != "#EXTM3U" or "#EXT-X-ENDLIST" not in lines:
        raise ValueError("Expected a complete VOD playlist")
    for line in lines:
        if (line.startswith("#") and "URI=" in line.upper()) or (
                line.startswith("#EXT-X-KEY:") and line != "#EXT-X-KEY:METHOD=NONE"):
            raise ValueError("Encrypted or externally referenced HLS is unsupported")
        if not line.strip() or line.startswith("#"):
            continue
        segment = (path.parent / line.strip()).resolve()
        if (not segment.is_relative_to(path.parent.resolve()) or not segment.is_file()
                or segment.suffix.lower() not in {".ts", ".m4s", ".mp4"}):
            raise ValueError("Unsafe or missing HLS segment")
    return path


def fingerprint_file(path: Path, ffmpeg: str, ffprobe: str) -> VisualFingerprint:
    """Read an explicitly supplied local media file, seeking to spaced samples."""
    path = path.resolve(strict=True)
    if path.is_file() and path.suffix.lower() == ".m3u8":
        path = local_playlist(path)
    elif not path.is_file() or path.suffix.lower() not in MEDIA_SUFFIXES:
        raise ValueError("Expected a local video file")
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-protocol_whitelist", "file,pipe",
         "-show_entries", "format=duration", "-of", "json", "-i", str(path)],
        capture_output=True, check=True, timeout=30)
    duration = float(json.loads(probe.stdout)["format"]["duration"])
    if not math.isfinite(duration) or duration < 3:
        raise ValueError("Video duration is too short or unknown")
    frames = []
    for i in range(SAMPLE_COUNT):
        position = 0.05 + 0.9 * i / (SAMPLE_COUNT - 1)
        sample = subprocess.run(
            [ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe",
             "-threads", "1", "-ss", f"{duration * position:.3f}", "-i", str(path),
             "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=9:8:flags=area,format=gray",
             "-threads", "1", "-f", "rawvideo", "pipe:1"],
            capture_output=True, check=True, timeout=45)
        frames.append(Frame(position, frame_hash(sample.stdout)))
    return VisualFingerprint(duration, tuple(frames))


def compare_fingerprints(a: VisualFingerprint, b: VisualFingerprint) -> dict:
    """Return conservative review evidence, allowing a small consistent time offset."""
    if a.version != VERSION or b.version != VERSION:
        raise ValueError("Unsupported fingerprint version")
    result = {"candidate": False, "matched": 0, "compared": 0, "similarity": 0.0}
    if min(a.duration, b.duration) <= 0 or min(a.duration, b.duration) / max(a.duration, b.duration) < 0.8:
        return result
    best = None
    for offset in (-0.06, 0.0, 0.06):
        used = set()
        distances = []
        for frame in a.frames:
            if frame.dhash is None:
                continue
            options = [(abs(other.position - frame.position - offset), j, other)
                       for j, other in enumerate(b.frames) if j not in used and other.dhash is not None]
            if not options:
                continue
            delta, j, other = min(options, key=lambda item: item[0])
            if delta > 0.045:
                continue
            used.add(j)
            distances.append((int(frame.dhash, 16) ^ int(other.dhash, 16)).bit_count())
        matched = sum(distance <= 10 for distance in distances)
        similarity = matched / len(distances) if distances else 0.0
        evidence = {"candidate": len(distances) >= 8 and matched >= 8 and similarity >= 0.8,
                    "matched": matched, "compared": len(distances), "similarity": round(similarity, 3)}
        if best is None or (evidence["candidate"], matched, similarity) > (
                best["candidate"], best["matched"], best["similarity"]):
            best = evidence
    return best or result
