import asyncio

import pytest

from app.services.encoder_settings import EncoderSelection
from app.services.transcode_plan import build_transcode_configuration_snapshot, validate_transcode_configuration_snapshot
from app.v2.domain.encoding import EncoderDevice, EncoderProfile, VideoCodec, ffmpeg_preset


@pytest.mark.parametrize(
    ("codec", "device", "expected"),
    [
        (VideoCodec.H264, EncoderDevice.CPU, "libx264"),
        (VideoCodec.H265, EncoderDevice.CPU, "libx265"),
        (VideoCodec.H264, EncoderDevice.NVIDIA, "h264_nvenc"),
        (VideoCodec.H265, EncoderDevice.NVIDIA, "hevc_nvenc"),
    ],
)
def test_encoder_profile_resolves_real_ffmpeg_encoders(codec, device, expected):
    assert EncoderProfile(codec, device).ffmpeg_encoder == expected


def test_nvenc_speed_presets_map_to_supported_nvenc_range():
    assert ffmpeg_preset("veryfast", EncoderDevice.NVIDIA) == "p3"
    assert ffmpeg_preset("medium", EncoderDevice.NVIDIA) == "p5"
    assert ffmpeg_preset("slow", EncoderDevice.NVIDIA) == "p6"
    assert ffmpeg_preset("medium", EncoderDevice.CPU) == "medium"


@pytest.mark.parametrize(
    ("codec", "acceleration", "expected"),
    [("h264", "cpu", "libx264"), ("h265", "cpu", "libx265"),
     ("h264", "nvidia", "h264_nvenc"), ("h265", "nvidia", "hevc_nvenc")],
)
def test_immutable_transcode_snapshot_keeps_encoder_choice(codec, acceleration, expected):
    selection = EncoderSelection(
        video_codec=codec,
        acceleration=acceleration,
        preset="veryfast",
        video_bitrate_percent=100,
        enabled_qualities=["360p"],
    )
    snapshot = asyncio.run(build_transcode_configuration_snapshot(None, selection))

    assert validate_transcode_configuration_snapshot(snapshot) is snapshot
    assert snapshot["encoder"]["video_codec"] == expected
    assert snapshot["encoder"]["codec_family"] == codec
    assert snapshot["encoder"]["acceleration"] == acceleration


def test_snapshot_rejects_mismatched_codec_and_encoder():
    selection = EncoderSelection(
        video_codec="h265", acceleration="cpu", preset="veryfast",
        video_bitrate_percent=100, enabled_qualities=["360p"],
    )
    snapshot = asyncio.run(build_transcode_configuration_snapshot(None, selection))
    snapshot["encoder"]["video_codec"] = "libx264"

    with pytest.raises(ValueError, match="do not match"):
        validate_transcode_configuration_snapshot(snapshot)
