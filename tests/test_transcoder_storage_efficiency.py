import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-transcoder-tests-32chars")
os.environ.setdefault("IP_PRIVACY_SALT", "test-salt-for-transcoder-tests-32chars")
os.environ.setdefault("ALLOWED_HOSTS", "localhost,127.0.0.1,test")
os.environ.setdefault("POSTGRES_PASSWORD", "test-password")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")
os.environ.setdefault("DATABASE_URL_SYNC", "postgresql://test:test@localhost/test")

from app.security.playback_session import quality_rank
from app.services.encoder_settings import EncoderPolicy
from app.services.transcode_plan import build_legacy_transcode_configuration_snapshot, validate_transcode_configuration_snapshot
from app.services.transcoder import (
    derive_rfc6381_codecs, execute_transcode_rendition, h264_crf_for_rendition, h265_crf_for_rendition,
    plan_codec_renditions, probe_source, select_quality_ladder, verify_transcoded_output,
)


class TestTranscoderStorageEfficiency(unittest.TestCase):
    def test_studio_package_rendition_size_counts_playlist_and_nested_segments(self):
        from app.workers.package_worker import calculate_rendition_size_bytes

        with tempfile.TemporaryDirectory(prefix="abv2-package-size-") as temporary:
            rendition = Path(temporary) / "720p"
            (rendition / "segments").mkdir(parents=True)
            (rendition / "index.m3u8").write_bytes(b"playlist")
            (rendition / "segments" / "seg_000.ts").write_bytes(b"segment-one")
            (rendition / "segments" / "seg_001.ts").write_bytes(b"segment-two-data")

            self.assertEqual(calculate_rendition_size_bytes(rendition), 35)

    def ladder(self, width=1920, height=1080):
        return select_quality_ladder(
            width, height, 8_000_000,
            enabled_qualities=["360p", "720p", "1080p", "1440p", "2160p"],
            allow_4k=True,
        )

    def test_native_h264_is_copied_and_lower_rungs_use_hevc(self):
        probe = {"width": 1920, "height": 1080, "video_codec": "h264", "pixel_format": "yuv420p",
                 "field_order": "progressive", "audio_codec": "aac", "has_audio": True}
        planned = plan_codec_renditions(self.ladder(), probe, "h265")
        native = next(r for r in planned if r["height"] == 1080)
        self.assertTrue(native["copy_source_video"])
        self.assertTrue(native["copy_source_audio"])
        self.assertEqual(native["video_codec_family"], "h264")
        self.assertTrue(all(r["video_codec_family"] == "h265" for r in planned if r["height"] < 1080 and not r["quality_label"].endswith("-h264")))
        self.assertTrue(any(r["video_codec_family"] == "h264" and r["height"] <= 720 for r in planned))
        self.assertFalse(any(r["height"] > 1080 for r in planned))

    def test_4k_h264_source_keeps_native_copy_and_adds_lower_h264_fallback(self):
        probe = {"width": 3840, "height": 2160, "video_codec": "h264", "pixel_format": "yuv420p",
                 "field_order": "progressive", "audio_codec": "aac", "has_audio": True}
        planned = plan_codec_renditions(self.ladder(3840, 2160), probe, "h265")
        native = next(r for r in planned if r["height"] == 2160)
        self.assertTrue(native["copy_source_video"])
        fallback = next(r for r in planned if r["quality_label"].endswith("-h264"))
        self.assertEqual(fallback["height"], 720)
        self.assertEqual(fallback["video_codec_expected"], "h264")
        self.assertFalse(fallback["copy_source_video"])

    def test_hevc_source_gets_same_resolution_h264_fallback(self):
        probe = {"width": 3840, "height": 2160, "video_codec": "hevc", "pixel_format": "yuv420p",
                 "field_order": "progressive", "audio_codec": "aac", "has_audio": True}
        planned = plan_codec_renditions(self.ladder(3840, 2160), probe, "h265")
        native = next(r for r in planned if r["height"] == 2160)
        self.assertTrue(native["copy_source_video"])
        fallback = next(r for r in planned if r["quality_label"].endswith("-h264"))
        self.assertEqual(fallback["height"], 720)
        self.assertEqual(fallback["video_codec"], "libx264")
        self.assertEqual(fallback["video_codec_expected"], "h264")
        self.assertFalse(fallback["copy_source_video"])

    def test_non_playable_source_is_encoded_and_h264_fallback_is_not_upscaled(self):
        probe = {"width": 1280, "height": 720, "video_codec": "h264", "pixel_format": "yuv422p",
                 "field_order": "progressive", "audio_codec": "ac3", "has_audio": True}
        planned = plan_codec_renditions(self.ladder(1280, 720), probe, "h265")
        self.assertTrue(all(not r["copy_source_video"] for r in planned))
        self.assertTrue(all(r["height"] <= 720 for r in planned))
        self.assertTrue(any(r["quality_label"].endswith("-h264") for r in planned))
        self.assertTrue(all(not r["copy_source_audio"] for r in planned))

    def test_h265_is_new_default_and_legacy_snapshot_validates(self):
        self.assertEqual(EncoderPolicy(preset="veryfast").video_codec, "h265")
        snapshot = validate_transcode_configuration_snapshot(build_legacy_transcode_configuration_snapshot())
        self.assertEqual(snapshot["encoder"]["codec_family"], "h265")

    def test_h265_crf_is_bounded_and_playback_policy_accepts_codec_suffix(self):
        probe = {"width": 1280, "height": 720, "fps": 25, "bitrate": 4_000_000}
        self.assertEqual(h265_crf_for_rendition({"height": 720}, probe), 27)
        self.assertGreater(h265_crf_for_rendition({"height": 720}, probe, 50), 27)
        self.assertEqual(quality_rank("1080p-h264"), 1080)
        self.assertEqual(quality_rank("2160p-h265"), 2160)

    def test_h264_crf23_policy_is_limited_to_720p(self):
        self.assertEqual(h264_crf_for_rendition({"height": 720}), 23)
        self.assertIsNone(h264_crf_for_rendition({"height": 480}))
        self.assertIsNone(h264_crf_for_rendition({"height": 1080}))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg is required")
    def test_real_hls_encode_keeps_source_and_outputs_decodable_hevc(self):
        with tempfile.TemporaryDirectory(prefix="abv2-transcode-test-") as temporary:
            root = Path(temporary)
            source = root / "source.mp4"
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=25:duration=4",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "96k", "-shortest", str(source),
            ], check=True, capture_output=True, text=True)
            source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
            probe = probe_source(source)
            ladder = plan_codec_renditions(
                select_quality_ladder(640, 480, probe["bitrate"], ["360p", "480p"], allow_4k=True), probe, "h265"
            )
            started = time.perf_counter()
            for index, rendition in enumerate(ladder):
                execute_transcode_rendition(
                    source, rendition, root / rendition["quality_label"], probe["fps"], probe["has_audio"],
                    probe["duration"], index, len(ladder), {"current": 5.0},
                    encoding_config={"video_codec": "libx265", "codec_family": "h265", "acceleration": "cpu",
                                     "preset": "veryfast", "threads": 2, "segment_duration_seconds": 2,
                                     "probe_info": probe, "video_bitrate_percent": 100},
                )
                rendition["rfc_codecs"] = derive_rfc6381_codecs(
                    root / rendition["quality_label"] / "seg_000.ts", probe["has_audio"]
                )
            elapsed = time.perf_counter() - started
            (root / "poster.webp").write_bytes(b"test poster placeholder")
            from app.services.transcoder import generate_master_playlist
            generate_master_playlist(ladder, root / "master.m3u8")
            verify_transcoded_output(root, ladder, probe["duration"])
            self.assertGreater(elapsed, 0)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_hash)
            hevc = next(r for r in ladder if r["video_codec_family"] == "h265")
            h264 = next(r for r in ladder if r["video_codec_family"] == "h264")
            self.assertIn("hvc1", hevc["rfc_codecs"])
            self.assertIn("avc1", h264["rfc_codecs"])
            self.assertTrue((root / hevc["quality_label"] / "index.m3u8").is_file())
            self.assertGreater(sum(p.stat().st_size for p in (root / hevc["quality_label"]).glob("*.ts")), 0)
            native = next(r for r in ladder if r["height"] == 480)
            self.assertTrue(native["copy_source_video"])
            self.assertTrue(native["copy_source_audio"])
            for rendition in ladder:
                segment = root / rendition["quality_label"] / "seg_000.ts"
                audio_probe = subprocess.run([
                    "ffprobe", "-v", "quiet", "-select_streams", "a:0",
                    "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(segment),
                ], check=True, capture_output=True, text=True)
                self.assertIn("aac", audio_probe.stdout)


if __name__ == "__main__":
    unittest.main()
