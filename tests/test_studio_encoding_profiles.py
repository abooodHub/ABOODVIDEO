from pathlib import Path

import pytest


class _CompletedProcess:
    def __init__(self):
        self.stdout = iter(["out_time_us=1000000\n", "progress=end\n"])
        self.stderr = iter(())
        self.returncode = 0

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode


@pytest.mark.parametrize(
    ("codec", "expected_encoder", "expected_flags"),
    [
        ("h264", "libx264", ["-crf", "20", "-maxrate", "5000k", "-bufsize", "10000k"]),
        ("h265", "libx265", ["-crf", "27", "-maxrate", "3000k", "-bufsize", "5000k"]),
    ],
)
def test_studio_720p_cpu_profiles_match_server(monkeypatch, tmp_path, codec, expected_encoder, expected_flags):
    from studio.core import encoder

    source = tmp_path / "source.mp4"
    source.write_bytes(b"sample")
    probe = {
        "width": 1920, "height": 1080, "duration_seconds": 1.0, "fps": 25.0,
        "has_audio": True, "audio_codec": "aac", "audio_channels": 2,
        "audio_sample_rate": "48000", "audio_profile": "LC",
        "video_codec": "h264", "pixel_format": "yuv420p", "video_profile": "High",
        "video_level": 40, "is_10bit": False,
    }
    monkeypatch.setattr(encoder, "probe_video", lambda _: probe)
    monkeypatch.setattr(encoder, "generate_poster_webp", lambda *_a, **_k: tmp_path / "poster.webp")
    monkeypatch.setattr(encoder, "resolve_encoder_choice", lambda *_a, **_k: expected_encoder)
    commands = []

    def launch(cmd, **_kwargs):
        commands.append(cmd)
        return _CompletedProcess()

    result = encoder.transcode_package_renditions(
        source, tmp_path / f"out-{codec}", ["720p"], encoder_choice="cpu",
        video_codec=codec, process_launcher=launch, process_runner=lambda *_a, **_k: None,
    )
    command = commands[0]
    for flag in expected_flags:
        assert flag in command
    assert command[command.index("-c:v") + 1] == expected_encoder
    assert result["encoder"] == expected_encoder
    assert result["rendition_methods"]["720p"]["video"] == expected_encoder
    assert result["rendition_methods"]["720p"]["audio"] == "copy"


def test_copy_matching_native_h264_rung_without_reencoding(monkeypatch, tmp_path):
    from studio.core import encoder

    source = tmp_path / "native-720.mp4"
    source.write_bytes(b"sample")
    probe = {
        "width": 1280, "height": 720, "duration_seconds": 1.0, "fps": 25.0,
        "has_audio": False, "video_codec": "h264", "pixel_format": "yuv420p",
        "video_profile": "High", "video_level": 40, "is_10bit": False,
    }
    monkeypatch.setattr(encoder, "probe_video", lambda _: probe)
    monkeypatch.setattr(encoder, "generate_poster_webp", lambda *_a, **_k: tmp_path / "poster.webp")
    monkeypatch.setattr(encoder, "resolve_encoder_choice", lambda *_a, **_k: "libx264")
    commands = []

    def launch(cmd, **_kwargs):
        commands.append(cmd)
        return _CompletedProcess()

    result = encoder.transcode_package_renditions(
        source, tmp_path / "native-out", ["720p"], encoder_choice="cpu",
        process_launcher=launch, process_runner=lambda *_a, **_k: None,
    )
    assert "-c:v" in commands[0] and commands[0][commands[0].index("-c:v") + 1] == "copy"
    assert result["rendition_methods"]["720p"]["source_video_mode"] == "COPY"


def test_h265_encoder_resolution_uses_matching_runtime_encoder(monkeypatch):
    from studio.core import hardware

    monkeypatch.setattr(hardware, "available_encoder_ids", lambda: ["h264_nvenc", "hevc_nvenc", "libx264", "libx265"])
    assert hardware.resolve_encoder_choice("gpu", "h265") == "hevc_nvenc"
    assert hardware.resolve_encoder_choice("cpu", "h265") == "libx265"
    assert hardware.resolve_encoder_choice("auto", "h264") == "h264_nvenc"


@pytest.mark.parametrize("probe_code", [0, 1])
def test_nvenc_8bit_cuda_probe_and_software_scaling(monkeypatch, tmp_path, probe_code):
    from studio.core import encoder

    monkeypatch.setattr(encoder, "probe_video", lambda _: {
        "width": 1920, "height": 1080, "duration_seconds": 1, "fps": 30,
        "video_codec": "h264", "pixel_format": "yuv420p", "has_audio": False,
    })
    monkeypatch.setattr(encoder, "generate_poster_webp", lambda *args, **kwargs: None)
    monkeypatch.setattr(encoder, "resolve_encoder_choice", lambda *args, **kwargs: "h264_nvenc")
    commands, probes = [], []

    def run(cmd, **kwargs):
        probes.append(cmd)
        return encoder.subprocess.CompletedProcess(cmd, probe_code)

    def launch(cmd, **kwargs):
        commands.append(cmd)
        return _CompletedProcess()

    encoder.transcode_package_renditions(
        tmp_path / "input.mp4", tmp_path / "out", ["720p", "480p"],
        encoder_choice="gpu", process_launcher=launch, process_runner=run,
    )
    assert len(probes) == 1
    assert len(commands) == 2
    for cmd in commands:
        assert cmd[cmd.index("-c:v") + 1] == "h264_nvenc"
        assert ("-hwaccel" in cmd) == (probe_code == 0)
        assert ("scale_cuda" in cmd[cmd.index("-vf") + 1]) == (probe_code == 0)
