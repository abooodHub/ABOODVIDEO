from pathlib import Path

path = Path("/app/app/api/v1/playback.py")
source = path.read_text(encoding="utf-8")
changes = [
    ('max_rank = int(ctx["session"].get("max_quality_rank") or 0) or None',
     'max_rank = min(int(ctx["session"].get("max_quality_rank") or 720), 720)'),
    ('allow_vip_renditions=_plan_can_access_vip_renditions(ctx.get("principal"))',
     'allow_vip_renditions=False'),
    ('db, video, token_data["active_generation_id"], allow_vip_renditions=legacy_vip_allowed,',
     'db, video, token_data["active_generation_id"], 720, allow_vip_renditions=False,'),
    ("request_rank is not None and request_rank > 1080", "request_rank is not None and request_rank > 720"),
    ("requested_rank is not None and requested_rank > 1080", "requested_rank is not None and requested_rank > 720"),
]
for old, new in changes:
    if source.count(old) != 1:
        raise SystemExit(f"Expected exactly one rollback guard patch target: {old}")
    source = source.replace(old, new, 1)
if source.count("_filter_master_variants(content, None,") != 2:
    raise SystemExit("Expected both session and legacy master playlist filters")
source = source.replace("_filter_master_variants(content, None,", "_filter_master_variants(content, 720,", 2)
source = source.replace("4K playback disabled while rollback image is active", "Paid playback disabled while rollback image is active")
path.write_text(source, encoding="utf-8")
