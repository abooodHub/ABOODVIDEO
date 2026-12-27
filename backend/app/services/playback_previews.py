"""Generate bounded, generation-scoped seek previews from a trusted source."""
import json
import logging
import math
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

PREVIEW_COLUMNS = 8
PREVIEW_ROWS = 8
PREVIEW_WIDTH = 160
PREVIEW_HEIGHT = 90
PREVIEW_MAX_FRAMES = PREVIEW_COLUMNS * PREVIEW_ROWS


def preview_layout(duration: float) -> dict | None:
    """Use at most 64 thumbnails, with a minimum ten-second interval."""
    if not math.isfinite(duration) or duration < 10:
        return None
    interval = max(10, math.ceil(duration / PREVIEW_MAX_FRAMES))
    return {
        "interval": interval,
        "count": min(PREVIEW_MAX_FRAMES, math.ceil(duration / interval)),
        "columns": PREVIEW_COLUMNS,
        "rows": PREVIEW_ROWS,
        "width": PREVIEW_WIDTH,
        "height": PREVIEW_HEIGHT,
    }


def generate_playback_previews(source: Path, duration: float, directory: Path) -> bool:
    """Preview failure must never invalidate an otherwise successful encode."""
    layout = preview_layout(duration)
    if not layout:
        return False
    sprite = directory / "preview.webp"
    manifest = directory / "preview.json"
    filters = (
        f"fps=1/{layout['interval']}:start_time=0:round=up,"
        f"scale={PREVIEW_WIDTH}:{PREVIEW_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={PREVIEW_WIDTH}:{PREVIEW_HEIGHT}:(ow-iw)/2:(oh-ih)/2,"
        f"setsar=1,tile={PREVIEW_COLUMNS}x{PREVIEW_ROWS}:padding=0:margin=0"
    )
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-threads", "2", "-skip_frame", "nokey", "-i", str(source.resolve()),
        "-filter_threads", "1", "-vf", filters, "-frames:v", "1",
        "-c:v", "libwebp", "-quality", "75", str(sprite.resolve()),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=180)
        if not sprite.is_file() or not sprite.stat().st_size:
            return False
        manifest.write_text(json.dumps(layout, separators=(",", ":")), encoding="utf-8")
        return True
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        logger.warning("Seek preview generation skipped: %s", type(exc).__name__)
        return False
