"""Batch policy results must match individual resolution."""
import uuid

import pytest

from app.core.database import AsyncSessionLocal
from app.models.folder import Folder
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.services.drive_service import DriveService


@pytest.mark.asyncio
async def test_batch_inherited_download_policy_matches_single():
    async with AsyncSessionLocal() as db:
        try:
            owner, parent, child = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
            db.add(User(id=owner, username=str(owner), email=f"{owner}@example.invalid",
                        hashed_password="test-only", role=UserRole.OWNER))
            await db.flush()
            db.add(Folder(id=parent, user_id=owner, name="Parent", allow_download_policy="DENY"))
            await db.flush()
            db.add(Folder(id=child, user_id=owner, name="Child", parent_id=parent))
            await db.flush()
            videos = [Video(id=uuid.uuid4(), user_id=owner, title=f"Clip {i}",
                            source_filename=f"{i}.mp4", status=VideoStatus.READY,
                            folder_id=child, allow_download_policy=policy)
                      for i, policy in enumerate(("INHERIT", "ALLOW", "DENY"))]
            db.add_all(videos)
            await db.flush()
            batched = await DriveService.get_effective_download_policies(db, videos)
            for video in videos:
                assert batched[video.id] == await DriveService.get_effective_download_policy(db, video)
        finally:
            await db.rollback()
