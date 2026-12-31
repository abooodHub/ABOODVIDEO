"""Series reporting uses period, ownership and last recorded quality."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import Response

from app.api.v1.admin_analytics import series_analytics
from app.models.series import Series
from app.models.user import User, UserRole
from app.models.video import Video, PlaybackSession, VideoStatus, VideoRendition


@pytest.mark.asyncio
async def test_series_totals_scoped_and_paginated(db_session, test_user):
    other = User(id=uuid.uuid4(), username="other_" + uuid.uuid4().hex,
                 email=uuid.uuid4().hex + "@example.test", hashed_password="test-only",
                 role=UserRole.OWNER, is_active=True)
    db_session.add(other)
    await db_session.flush()
    series = Series(id=uuid.uuid4(), owner_id=test_user.id, title="Series A")
    other_series = Series(id=uuid.uuid4(), owner_id=other.id, title="Series B")
    db_session.add_all([series, other_series])
    await db_session.flush()
    videos = [Video(id=uuid.uuid4(), user_id=owner, series_id=sid, title="Episode",
                    source_filename="test.mp4", status=VideoStatus.READY)
              for owner, sid in [(test_user.id, series.id), (other.id, other_series.id)]]
    db_session.add_all(videos)
    await db_session.flush()
    db_session.add_all([VideoRendition(video_id=v.id, quality_label="720p",
        resolution_width=1280, resolution_height=720, size_bytes=size, is_ready=True)
        for v, size in zip(videos, [123456, 987654])])
    now = datetime.now(timezone.utc)
    for video, age, quality, complete in [(videos[0], 1, "1080p", True),
                                           (videos[0], 2, "720p", False),
                                           (videos[0], 40, "4K", True),
                                           (videos[1], 1, "4K", True)]:
        db_session.add(PlaybackSession(id=uuid.uuid4(), video_id=video.id,
            session_id=uuid.uuid4().hex, ip_hash=uuid.uuid4().hex,
            started_at=now - timedelta(days=age), last_heartbeat_at=now,
            bytes_served=1024, quality=quality, is_completed=complete))
    await db_session.flush()
    result = await series_analytics(Response(), 30, 1, 15, "traffic", db_session, test_user)
    assert result["total"] == 1
    item, = result["items"]
    assert (item["name"], item["views"], item["visitors"], item["traffic_bytes"]) == ("Series A", 1, 2, 2048)
    assert {q["quality"] for q in item["qualities"]} == {"1080p", "720p"}
    assert item["stored_rendition_bytes"] == 123456
    assert all(q["traffic_bytes"] == 1024 for q in item["qualities"])
    empty = await series_analytics(Response(), 30, 2, 15, "views", db_session, test_user)
    assert empty["items"] == []
    filtered = await series_analytics(Response(), 30, 1, 15, "traffic", db_session, test_user,
                                      q="Series A", quality="720p")
    assert filtered["total"] == 1
    assert filtered["items"][0]["traffic_bytes"] == 1024
    assert filtered["items"][0]["views"] == 0
