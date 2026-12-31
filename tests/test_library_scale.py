"""Measure paged library access on synthetic, rolled-back rows."""
import json
import time
import uuid

import pytest
from sqlalchemy import event, insert

from app.core.database import AsyncSessionLocal, async_engine
from app.models.user import User, UserRole
from app.models.video import Video, VideoStatus
from app.services.drive_service import DriveService


@pytest.mark.asyncio
async def test_library_pages_with_5000_episodes():
    async with AsyncSessionLocal() as db:
        try:
            owner = uuid.uuid4()
            db.add(User(id=owner, username=str(owner), email=f"{owner}@example.invalid",
                        hashed_password="test-only", role=UserRole.OWNER))
            await db.flush()
            for start in range(0, 5000, 500):
                await db.execute(insert(Video), [
                    {"id": uuid.uuid4(), "user_id": owner, "title": f"Episode {i:05d}",
                     "source_filename": f"{i}.mp4", "status": VideoStatus.READY}
                    for i in range(start, start + 500)])
            queries = []
            def count(*args):
                queries.append(1)
            event.listen(async_engine.sync_engine, "before_cursor_execute", count)
            try:
                started = time.perf_counter()
                first = await DriveService.get_scope_contents(db, user_id=owner, paged=True, limit=100)
                second = await DriveService.get_scope_contents(db, user_id=owner, paged=True, limit=100, page=2)
                elapsed = time.perf_counter() - started
            finally:
                event.remove(async_engine.sync_engine, "before_cursor_execute", count)
            assert first["total_items"] == second["total_items"] == 5000
            assert len(first["items"]) == len(second["items"]) == 100
            assert not ({v["id"] for v in first["videos"]} & {v["id"] for v in second["videos"]})
            assert len(queries) < 40
            print("LIBRARY_BENCHMARK " + json.dumps({"videos": 5000, "pages": 2,
                  "page_size": 100, "sql_queries": len(queries), "seconds": round(elapsed, 3)}))
        finally:
            await db.rollback()
