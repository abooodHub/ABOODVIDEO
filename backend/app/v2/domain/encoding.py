"""Validated video encoder profiles shared by planning and execution."""
from dataclasses import dataclass
from enum import StrEnum


class VideoCodec(StrEnum):
    H264 = "h264"
    H265 = "h265"


class EncoderDevice(StrEnum):
    CPU = "cpu"
    NVIDIA = "nvidia"


@dataclass(frozen=True, slots=True)
class EncoderProfile:
    codec: VideoCodec
    device: EncoderDevice

    @property
    def ffmpeg_encoder(self) -> str:
        return {
            (VideoCodec.H264, EncoderDevice.CPU): "libx264",
            (VideoCodec.H265, EncoderDevice.CPU): "libx265",
            (VideoCodec.H264, EncoderDevice.NVIDIA): "h264_nvenc",
            (VideoCodec.H265, EncoderDevice.NVIDIA): "hevc_nvenc",
        }[(self.codec, self.device)]

    @property
    def catalog_codec(self) -> str:
        return self.codec.value


def ffmpeg_preset(preset: str, device: EncoderDevice) -> str:
    """Map the shared speed scale to NVENC p1..p7 without changing CPU profiles."""
    if device is EncoderDevice.CPU:
        return preset
    return {
        "ultrafast": "p1", "superfast": "p2", "veryfast": "p3",
        "faster": "p4", "fast": "p4", "medium": "p5",
        "slow": "p6", "slower": "p7", "veryslow": "p7",
    }[preset]
