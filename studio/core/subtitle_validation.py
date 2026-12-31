"""Validate declared text subtitles before sending a package."""
import re

from studio.core.recovery_validation import package_file


def validate_subtitles(root, subtitles):
    for subtitle in subtitles or []:
        path = package_file(root, subtitle.get("path", ""))
        if path is None:
            raise ValueError("ملف الترجمة المعلن غير موجود.")
        raw = path.read_bytes()
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        else:
            text = raw.decode("utf-8-sig")
        fmt = str(subtitle.get("format") or path.suffix.lstrip(".")).lower()
        if fmt in {"ass", "ssa"}:
            valid = "[events]" in text.lower() and re.search(r"(?im)^Dialogue\s*:", text)
        elif fmt == "vtt":
            valid = text.lstrip().startswith("WEBVTT") and "-->" in text
        elif fmt == "srt":
            valid = "-->" in text
        else:
            raise ValueError(f"صيغة ترجمة غير مدعومة للتحقق: {fmt}")
        if not valid:
            raise ValueError(f"ملف الترجمة لا يحتوي على مقاطع صالحة: {path.name}")
