"""Normalize stored codec names and RFC 6381 video codec identifiers."""
import re

_ALIASES = {
    "h264": "h264", "avc": "h264", "avc1": "h264", "avc3": "h264",
    "libx264": "h264", "x264": "h264",
    "h265": "h265", "hevc": "h265", "hvc1": "h265", "hev1": "h265",
    "libx265": "h265", "x265": "h265",
}


def video_codec_family(value: str | None) -> str | None:
    """Return None for unknown codecs so entitlement checks remain fail-closed."""
    name = (value or "").strip().lower()
    if name in _ALIASES:
        return _ALIASES[name]
    if re.fullmatch(r"avc[13]\.[0-9a-f]{6}", name):
        return "h264"
    if re.fullmatch(r"(?:hvc1|hev1)\.[a-z0-9]+(?:\.[a-z0-9]+)*", name):
        return "h265"
    return None
