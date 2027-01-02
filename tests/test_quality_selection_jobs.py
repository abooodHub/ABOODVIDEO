import asyncio
import json
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1.admin_quality_settings import QualitySelectionJobPayload
from app.core.config import settings
from app.services import quality_selection_jobs as jobs
from app.services.series_quality_delete import inspect_directory


class MemoryRedis:
    def __init__(self):
        self.data = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, *, ex=None, nx=False):
        if nx and key in self.data:
            return False
        self.data[key] = value
        return True

    async def delete(self, key):
        self.data.pop(key, None)

    async def eval(self, script, count, key, value):
        if self.data.get(key) == value:
            del self.data[key]


def payload(**kwargs):
    return QualitySelectionJobPayload(job_id=uuid4(), items=[{"type": "video", "id": uuid4()}],
                                      qualities=["360p"], **kwargs)


@pytest.mark.asyncio
async def test_jobs_are_idempotent_and_private(monkeypatch):
    redis = MemoryRedis()
    monkeypatch.setattr(jobs, "get_session_client", lambda: redis)
    gate = asyncio.Event()

    async def run(*args):
        await gate.wait()

    monkeypatch.setattr(jobs, "_run", run)
    owner = uuid4()
    request = payload()
    assert (await jobs.start_job(request, owner))["status"] == "queued"
    assert (await jobs.start_job(request, owner))["job_id"] == str(request.job_id)
    with pytest.raises(HTTPException) as err:
        await jobs.read_job(request.job_id, uuid4())
    assert err.value.status_code == 404
    with pytest.raises(HTTPException) as err:
        await jobs.start_job(payload(), owner)
    assert err.value.status_code == 409
    gate.set()
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_worker_records_result_and_releases_lock(monkeypatch):
    from app.api.v1 import admin_quality_settings as api

    redis = MemoryRedis()
    monkeypatch.setattr(jobs, "get_session_client", lambda: redis)

    class Session:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass

    async def execute(request, response, db, actor):
        assert request.confirm is None
        return {"eligible_count": 2}

    monkeypatch.setattr(jobs, "AsyncSessionLocal", Session)
    monkeypatch.setattr(api, "delete_selected_qualities", execute)
    request, owner = payload(), uuid4()
    await jobs.start_job(request, owner)
    await asyncio.gather(*list(jobs._tasks))
    result = await jobs.read_job(request.job_id, owner)
    assert result["status"] == "completed" and result["result"]["eligible_count"] == 2
    assert await redis.get(jobs.lock_key(owner)) is None


def test_inspection_rejects_unmanaged_files(tmp_path, monkeypatch):
    video, generation = uuid4(), uuid4()
    monkeypatch.setattr(settings, "STORAGE_VIDEOS_PATH", str(tmp_path))
    folder = tmp_path / str(video) / "generations" / str(generation) / "360p"
    folder.mkdir(parents=True)
    (folder / "index.m3u8").write_bytes(b"abc")
    (folder / "seg.ts").write_bytes(b"12345")
    path = f"generations/{generation}/360p/index.m3u8"
    assert inspect_directory(video, generation, "360p", path, None) == (folder, 8)
    (folder / "other.txt").write_text("unsafe")
    assert inspect_directory(video, generation, "360p", path, None) is None
