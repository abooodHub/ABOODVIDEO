import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import AsyncSessionLocal
from app.models.folder import Folder
from app.models.share import Share
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.services.drive_service import DriveService
from app.services.health_service import HealthService
from app.api.v1 import admin_dashboard


@pytest.mark.asyncio
async def test_search_batches_shared_folder_ancestors():
    async with AsyncSessionLocal() as db:
        try:
            owner, parent, child = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
            db.add(User(id=owner, username=owner.hex, email=owner.hex+"@example.invalid",
                        hashed_password="test-only", role=UserRole.OWNER))
            await db.flush()
            db.add(Folder(id=parent, user_id=owner, name="Parent"))
            await db.flush()
            db.add(Folder(id=child, user_id=owner, parent_id=parent, name="Child"))
            await db.flush()
            db.add_all(Video(id=uuid.uuid4(), user_id=owner, title=f"SearchClip {i}",
                             source_filename=f"clip{i}.mp4", status=VideoStatus.READY,
                             folder_id=child) for i in range(25))
            await db.flush()
            class CountingSession:
                def __init__(self):
                    self.queries = 0
                async def execute(self, *args, **kwargs):
                    self.queries += 1
                    return await db.execute(*args, **kwargs)
                async def get(self, *args, **kwargs):
                    raise AssertionError("Search should batch folder lookups")
            counted = CountingSession()
            result = await DriveService.get_scope_contents(counted, user_id=owner, search_query="SearchClip")
            assert result["total_items"] == 25
            assert all(v["location_path"].endswith("Parent / Child") for v in result["videos"])
            assert counted.queries == 3
        finally:
            await db.rollback()


@pytest.mark.asyncio
async def test_dashboard_counts_all_shares_and_reuses_storage(monkeypatch):
    calls = []
    async def health(*, include_storage=False):
        calls.append(include_storage)
        return {"services": {}, "storage": {"status": "healthy", "details": {}}}
    monkeypatch.setattr(HealthService, "get_overall_health", health)
    monkeypatch.setattr(admin_dashboard, "_read_worker_summary", lambda: {"status": "ONLINE"})
    async with AsyncSessionLocal() as db:
        try:
            owner = uuid.uuid4()
            user = User(id=owner, username=owner.hex, email=owner.hex+"@example.invalid",
                        hashed_password="test-only", role=UserRole.OWNER)
            db.add(user)
            await db.flush()
            now = datetime.now(timezone.utc)
            db.add_all(Share(id=uuid.uuid4(), owner_id=owner, target_type="video",
                             target_id=uuid.uuid4(), token=uuid.uuid4().hex,
                             revoked_at=now if i == 0 else None,
                             expires_at=now-timedelta(days=1) if i == 1 else None)
                       for i in range(505))
            await db.flush()
            result = await admin_dashboard.get_admin_dashboard_summary(db, user)
            assert result["shares"] == {"total": 505, "active": 503}
            assert calls == [True]
        finally:
            await db.rollback()
