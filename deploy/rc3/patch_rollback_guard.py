from pathlib import Path
p = Path("/app/app/api/v1/playback.py")
s = p.read_text()
changes = [
    ("    if not session_allows_quality(session, subpath):\n", "    if (subpath or '').lower().endswith('.mp4'):\n        raise HTTPException(status_code=403, detail=\"Direct source playback disabled while rollback image is active\")\n    request_rank = quality_rank((subpath or '').split('/', 1)[0])\n    if request_rank is not None and request_rank > 1080:\n        raise HTTPException(status_code=403, detail=\"4K playback disabled while rollback image is active\")\n    if not session_allows_quality(session, subpath):\n"),
    ("    requested_quality = (subpath or \"\").split(\"/\", 1)[0]\n", "    requested_quality = (subpath or \"\").split(\"/\", 1)[0]\n    if (subpath or '').lower().endswith('.mp4'):\n        raise HTTPException(status_code=403, detail=\"Direct source playback disabled while rollback image is active\")\n"),
    ("    if rendition and rendition.is_vip_only and not _plan_can_access_vip_renditions(ctx.get(\"principal\")):\n", "    if rendition and rendition.is_vip_only:\n"),
    ("    if requested_rank is not None and f\"{requested_rank}p\" not in global_allowed:\n", "    if requested_rank is not None and requested_rank > 1080:\n        raise HTTPException(status_code=403, detail=\"4K playback disabled while rollback image is active\")\n    if requested_rank is not None and f\"{requested_rank}p\" not in global_allowed:\n"),
    ("    if rendition and rendition.is_vip_only and not legacy_vip_allowed:\n", "    if rendition and rendition.is_vip_only:\n"),
]
for old, new in changes:
    count = s.count(old)
    if count != 1:
        raise SystemExit(f"Expected one rollback guard patch target, found {count}: {old.strip()}")
    s = s.replace(old, new, 1)
p.write_text(s)
