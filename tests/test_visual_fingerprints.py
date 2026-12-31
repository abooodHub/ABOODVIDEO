"""Approximate matching must provide review evidence only."""
import random
from pathlib import Path
import shutil
import subprocess

import pytest

from app.services.visual_fingerprints import (
    Frame, VisualFingerprint, compare_fingerprints, fingerprint_file, frame_hash,
)


def sample(seed=1, duration=120):
    rng = random.Random(seed)
    return VisualFingerprint(duration, tuple(
        Frame(0.05 + 0.9 * i / 11, f"{rng.getrandbits(64):016x}") for i in range(12)))


def test_similarity_and_different_content():
    original = sample()
    assert compare_fingerprints(original, original)["candidate"]
    assert not compare_fingerprints(original, sample(2))["candidate"]
    assert not compare_fingerprints(original, sample(duration=50))["candidate"]


def test_reencoded_hashes_and_insufficient_evidence():
    original = sample()
    changed = VisualFingerprint(120, tuple(Frame(f.position, f"{int(f.dhash, 16) ^ 15:016x}")
                                           for f in original.frames))
    assert compare_fingerprints(original, changed)["candidate"]
    blank = VisualFingerprint(120, tuple(Frame(f.position, None) for f in original.frames))
    assert not compare_fingerprints(original, blank)["candidate"]
    assert frame_hash(bytes([0] * 72)) is None
    with pytest.raises(ValueError):
        frame_hash(b"bad")


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                    reason="requires local FFmpeg")
def test_real_reencode(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    original, smaller = tmp_path / "original.mp4", tmp_path / "smaller.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24",
                    "-t", "8", "-c:v", "libx264", "-threads", "1", str(original)], check=True)
    subprocess.run([ffmpeg, "-v", "error", "-i", str(original), "-vf", "scale=320:180",
                    "-c:v", "libx264", "-crf", "24", "-threads", "1", str(smaller)], check=True)
    a = fingerprint_file(original, ffmpeg, ffprobe)
    b = fingerprint_file(smaller, ffmpeg, ffprobe)
    assert compare_fingerprints(a, b)["candidate"]
    hls = tmp_path / "480p"
    hls.mkdir()
    subprocess.run([ffmpeg, "-v", "error", "-i", str(smaller), "-c", "copy",
                    "-hls_time", "2", "-hls_list_size", "0", "-hls_segment_filename",
                    str(hls / "seg_%03d.ts"), str(hls / "index.m3u8")], check=True)
    master = tmp_path / "master.m3u8"
    master.write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1000\n480p/index.m3u8\n")
    assert compare_fingerprints(b, fingerprint_file(master, ffmpeg, ffprobe))["candidate"]


def test_local_playlist_accepts_high_resolution_only(tmp_path):
    from app.services.visual_fingerprints import local_playlist
    variant = tmp_path / "2160p"
    variant.mkdir()
    (variant / "segment.ts").write_bytes(b"test")
    (variant / "index.m3u8").write_text("#EXTM3U\n#EXTINF:1,\nsegment.ts\n#EXT-X-ENDLIST\n", encoding="utf-8")
    master = tmp_path / "master.m3u8"
    master.write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1000\n2160p/index.m3u8\n", encoding="utf-8")
    assert local_playlist(master) == variant / "index.m3u8"
