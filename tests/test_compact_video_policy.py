from studio.core.encoder import can_copy_2160p_video
from studio.core.presets import preset_identity


def test_sdr_hevc_copy_requires_supported_profile_and_soft_subtitles():
    probe = dict(width=3840, height=2160, video_codec="hevc",
                 video_profile="Main 10", pixel_format="yuv420p10le",
                 video_level=150, fps=30, is_hdr=False)
    assert can_copy_2160p_video(probe)
    assert not can_copy_2160p_video(probe, "hardsub")
    for change in ({"is_hdr": True}, {"is_hdr": None}, {"fps": 60},
                   {"video_profile": "Rext"}, {"pixel_format": "yuv444p10le"}):
        assert not can_copy_2160p_video({**probe, **change})


def test_balanced_profile_uses_compact_rates():
    profile = preset_identity("balanced", True)
    assert profile["video_bitrate_bps_per_rendition"]["1080p"] == 3_600_000
    assert profile["video_bitrate_bps_per_rendition"]["480p"] == 800_000
    assert profile["video_bitrate_bps_per_rendition"]["720p"] == 2_500_000
