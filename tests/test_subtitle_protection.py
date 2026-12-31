from pathlib import Path
import pytest
from app.services.subtitle_protection import render_window, timestamp

ASS = r"""[Script Info]
Title: Test
[Aegisub Project Garbage]
Video File: private.mkv
[V4+ Styles]
Format: Name, Fontname
Style: Default,Arial
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:17.00,Default,,0,0,0,,{\\t(0,1000,\\fs30)}Hello, world
Dialogue: 0,0:00:18.00,0:00:20.00,Default,,0,0,0,,Later
Comment: 0,0:00:00.00,0:00:10.00,Default,,0,0,0,,private comment
"""

def test_windows_preserve_overlapping_events(tmp_path):
    p = tmp_path / "sample.ass"
    p.write_text(ASS, encoding="utf8")
    first, second = render_window(p, 0), render_window(p, 1)
    assert "Hello, world" in first and "Hello, world" in second
    assert "0:00:01.00,0:00:17.00" in second
    assert "Later" not in first and "Later" in second
    assert "private.mkv" not in first and "private comment" not in first
    assert "Style: Default,Arial" in first

def test_invalid_format_fails_closed(tmp_path):
    p = tmp_path / "bad.ass"
    p.write_text("[Events]\\nFormat: Text, Start, End\\n", encoding="utf8")
    with pytest.raises(ValueError):
        render_window(p, 0)

def test_timestamp():
    assert timestamp("1:02:03.45") == 3723.45
    with pytest.raises(ValueError):
        timestamp("bad")
