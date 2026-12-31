"""Independent helpers for batch profiles, history and source identity."""
import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Optional
from studio.core.batch_store import _as_dict
from studio.core.encoder import can_copy_2160p_video
from studio.core.presets import normalize_preset_name, preset_identity, expected_output_size, selected_qualities

_ENCODER_HISTORY_LOCK = threading.Lock()


def _persist_encoder_history_sample(profile_path: Path, profile_key: str, profile: Dict[str, Any]) -> None:
    """Merge and atomically persist a benchmark sample across concurrent encodes."""
    profile_path = Path(profile_path)
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    with _ENCODER_HISTORY_LOCK:
        try:
            history = json.loads(profile_path.read_text(encoding="utf-8")) if profile_path.exists() else {}
        except (OSError, ValueError):
            history = {}
        history = _as_dict(history)
        prior = _as_dict(history.get(profile_key))
        prior_samples = int(prior.get("samples", 0))
        prior_mean = float(prior.get("mean_speed_multiplier", 0) or 0)
        # Preserve the unrounded accumulator so repeated samples do not drift
        # from rounding the running mean at every write. Older history files
        # only have a mean, so reconstruct a best available starting sum.
        prior_sum = float(prior.get("sum_speed_multiplier", prior_mean * prior_samples) or 0)
        measured_speed = float(profile.get("speed_multiplier") or 0)
        updated = dict(profile)
        updated["samples"] = prior_samples + 1
        speed_sum = prior_sum + measured_speed
        updated["sum_speed_multiplier"] = round(speed_sum, 12)
        updated["mean_speed_multiplier"] = round(speed_sum / (prior_samples + 1), 4)
        history[profile_key] = updated
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=profile_path.parent,
                prefix=f".{profile_path.name}.", suffix=".tmp", delete=False,
            ) as temp_file:
                temp_path = Path(temp_file.name)
                json.dump(history, temp_file, indent=2)
                temp_file.flush()
                os.fsync(temp_file.fileno())
            os.replace(temp_path, profile_path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

def _job_preset_snapshot(episode: Dict[str, Any], preset: Any, include_360p: bool) -> Dict[str, Any]:
    name = normalize_preset_name(preset)
    identity = preset_identity(name, include_360p)
    probe = {
        "width": episode.get("source_width", 0), "height": episode.get("source_height", 0),
        "video_codec": episode.get("source_video_codec", ""),
        "video_profile": episode.get("source_video_profile", ""),
        "video_level": episode.get("source_video_level", 0),
        "pixel_format": episode.get("source_pixel_format", ""), "fps": episode.get("source_fps", 0),
        "is_hdr": episode.get("source_is_hdr"),
    }
    four_k_copy = can_copy_2160p_video(probe)
    allowed = selected_qualities(int(episode.get("source_width") or 0), int(episode.get("source_height") or 0), include_360p)
    identity.update({key: episode.get(key) for key in (
        "source_width", "source_height", "source_video_codec", "source_video_profile",
        "source_video_level", "source_pixel_format", "source_fps", "source_video_bitrate_bps",
        "source_audio_codec", "source_audio_profile", "source_audio_channels",
        "source_audio_sample_rate", "source_audio_bitrate_bps", "source_bytes", "duration_seconds",
    ) if key in episode})
    estimate = expected_output_size(
        float(episode.get("duration_seconds") or 0), name, include_360p, allowed,
        four_k_copy=four_k_copy, source_file_bytes=int(episode.get("source_bytes") or 0),
        source_video_bitrate_bps=int(episode.get("source_video_bitrate_bps") or 0),
        source_audio_bitrate_bps=int(episode.get("source_audio_bitrate_bps") or 0),
    )
    return {**identity, "selected_qualities": allowed, "four_k_video_mode": "COPY" if four_k_copy else "TRANSCODE",
            "expected_output_bytes": estimate["estimated_output_bytes"],
            "expected_output_by_rendition_bytes": estimate["per_rendition_bytes"],
            "expected_output_is_estimate": True}


def _sha256_if_file(path_value: Any, cancel_event=None, progress_callback=None) -> Optional[str]:
    if not path_value:
        return None
    path = Path(str(path_value))
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    hashed = 0
    total = path.stat().st_size
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            if cancel_event and cancel_event.is_set():
                raise RuntimeError("تم إلغاء التحقق من المصدر.")
            digest.update(chunk)
            hashed += len(chunk)
            if progress_callback:
                progress_callback(hashed, total)
    return digest.hexdigest()


