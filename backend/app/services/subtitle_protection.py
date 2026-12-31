"""Window ASS events without changing their original timestamps or override tags."""
import json
import re
from functools import lru_cache
from pathlib import Path

from app.models.setting import SystemSetting

POLICY_KEY = "subtitle_protection_v1"
DEFAULT_POLICY = {"enabled": True, "allow_font_choice": True, "dialogue_styles": ["Default"]}
WINDOW = 15


async def get_policy(db):
    row = await db.get(SystemSetting, POLICY_KEY)
    if not row:
        return dict(DEFAULT_POLICY)
    try:
        data = json.loads(row.value)
        return {**DEFAULT_POLICY, **data}
    except (ValueError, TypeError):
        return dict(DEFAULT_POLICY)


def timestamp(value):
    m = re.fullmatch(r"\s*(\d+):(\d{2}):(\d{2})[.](\d{1,3})\s*", value)
    if not m:
        raise ValueError("Invalid ASS timestamp")
    h, minute, sec, fraction = m.groups()
    return int(h)*3600 + int(minute)*60 + int(sec) + float("0."+fraction)


@lru_cache(maxsize=32)
def _parse(path, mtime, size):
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    section = ""
    header, events, tail = [], [], []
    fields = None
    seen_events = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped.casefold()
            if section == "[events]":
                seen_events = True
                header.append("[Events]")
                continue
            if section in ("[aegisub project garbage]", "[aegisub extradata]"):
                continue
        if section.startswith("[aegisub"):
            continue
        if section == "[events]":
            if stripped.lower().startswith("format:"):
                fields = [x.strip().lower() for x in line.split(":", 1)[1].split(",")]
                if not all(x in fields for x in ("start", "end", "text")) or fields[-1] != "text":
                    raise ValueError("Unsupported ASS event format")
                header.append(line)
            elif stripped.lower().startswith(("dialogue:", "comment:")):
                if not fields:
                    raise ValueError("Missing ASS event format")
                parts = line.split(":", 1)[1].split(",", len(fields)-1)
                if len(parts) != len(fields):
                    raise ValueError("Invalid ASS event")
                start, end = timestamp(parts[fields.index("start")]), timestamp(parts[fields.index("end")])
                if stripped.lower().startswith("dialogue:"):
                    events.append((start, end, line))
            continue
        if seen_events:
            tail.append(line)
        elif not re.match(r"\s*;", line):
            header.append(line)
    if not seen_events or not fields:
        raise ValueError("Unsupported ASS file")
    return "\n".join(header)+"\n", tuple(events), "\n".join(tail)


def render_window(path, index):
    stat = path.stat()
    header, events, tail = _parse(str(path), stat.st_mtime_ns, stat.st_size)
    start, end = index * WINDOW, (index+1) * WINDOW
    return header + "\n".join(line for a, b, line in events if a < end and b > start) + "\n" + tail
