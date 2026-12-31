"""Root/folder paging preserves ownership, container order, filtering and counts."""
import uuid

import pytest

from app.core.database import AsyncSessionLocal
from app.models.folder import Folder
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.services.drive_service import DriveService


@pytest.mark.asyncio
async def test_root_and_folder_pages_are_stable_and_scoped():
    async with AsyncSessionLocal() as db:
        try:
            owner, other = uuid.uuid4(), uuid.uuid4()
            for uid in (owner, other):
                db.add(User(id=uid, username=str(uid), email=f"{uid}@example.invalid",
                            hashed_password="test-only", role=UserRole.OWNER))
            await db.flush()
            folder_id = uuid.uuid4()
            db.add(Folder(id=folder_id, user_id=owner, name="Folder"))
            await db.flush()
            db.add_all([Video(id=uuid.uuid4(), user_id=owner, title=f"Clip {i}",
                              source_filename=f"clip-{i}.mp4", status=VideoStatus.READY,
                              folder_id=folder_id if i >= 4 else None, source_size_bytes=i+1)
                        for i in range(7)])
            db.add(Video(id=uuid.uuid4(), user_id=other, title="Private", source_filename="private.mp4",
                         status=VideoStatus.READY))
            await db.flush()
            async def scope(**kwargs):
                return await DriveService.get_scope_contents(db, user_id=owner, paged=True, limit=3, **kwargs)
            first = await scope(page=1)
            second = await scope(page=2)
            assert first["server_paged"] and first["total_items"] == 5 and first["pages"] == 2
            assert first["items"][0]["type"] == "folder"
            assert len(first["videos"]) == 2 and len(second["videos"]) == 2
            assert len({v["id"] for v in first["videos"] + second["videos"]}) == 4
            filtered = await scope(scope_query="Clip 2", sort_key="size", sort_direction="desc")
            assert filtered["total_items"] == 1 and filtered["videos"][0]["title"] == "Clip 2"
            folder = await scope(scope_id=str(folder_id), scope_type="folder", sort_key="size", sort_direction="desc")
            assert [v["title"] for v in folder["videos"]] == ["Clip 6", "Clip 5", "Clip 4"]
            with pytest.raises(PermissionError):
                await DriveService.get_scope_contents(db, user_id=other, scope_id=str(folder_id),
                                                       scope_type="folder", paged=True)
            legacy = await DriveService.get_scope_contents(db, user_id=owner)
            assert "server_paged" not in legacy and legacy["total_items"] == 5
        finally:
            await db.rollback()
