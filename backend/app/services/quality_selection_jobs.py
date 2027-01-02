"""Bounded, authenticated background jobs for large quality selections."""
import asyncio
import hashlib
import json
import logging
import time
from types import SimpleNamespace

from fastapi import HTTPException, Response
from redis.exceptions import RedisError

from app.core.database import AsyncSessionLocal
from app.core.redis import get_session_client

log = logging.getLogger(__name__)
TTL = 24 * 60 * 60
LOCK_TTL = 6 * 60 * 60
_tasks = set()


def job_key(job_id):
    return f"quality-selection:job:{job_id}"


def lock_key(owner):
    return f"quality-selection:owner:{owner}"


async def read_job(job_id, owner):
    try:
        raw = await get_session_client().get(job_key(job_id))
    except RedisError as exc:
        raise HTTPException(503, "Job storage unavailable") from exc
    if not raw:
        raise HTTPException(404, "Job not found")
    data = json.loads(raw)
    if data["owner"] != str(owner):
        raise HTTPException(404, "Job not found")
    if data["status"] in ("queued", "running") and time.time() - data["updated_at"] > LOCK_TTL:
        return {"job_id": str(job_id), "status": "unknown"}
    return {k: v for k, v in data.items() if k not in ("owner", "fingerprint")}


async def start_job(payload, owner):
    redis = get_session_client()
    key = job_key(payload.job_id)
    body = payload.model_dump(mode="json", exclude={"job_id"})
    fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    state = {"job_id": str(payload.job_id), "owner": str(owner), "fingerprint": fingerprint,
             "status": "queued", "updated_at": time.time()}
    try:
        created = await redis.set(key, json.dumps(state), ex=TTL, nx=True)
        if not created:
            raw = await redis.get(key)
            existing = json.loads(raw) if raw else {}
            if existing.get("owner") != str(owner) or existing.get("fingerprint") != fingerprint:
                raise HTTPException(409, "Job identifier already used")
            return await read_job(payload.job_id, owner)
        if not await redis.set(lock_key(owner), str(payload.job_id), ex=LOCK_TTL, nx=True):
            await redis.delete(key)
            raise HTTPException(409, "Another quality operation is running")
    except RedisError as exc:
        raise HTTPException(503, "Job storage unavailable") from exc
    task = asyncio.create_task(_run(payload, owner, state))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"job_id": str(payload.job_id), "status": "queued"}


async def _run(payload, owner, state):
    from app.api.v1.admin_quality_settings import delete_selected_qualities, QualitySelectionPayload
    redis = get_session_client()
    key = job_key(payload.job_id)

    async def save(status, **extra):
        state.update(status=status, updated_at=time.time(), **extra)
        await redis.set(key, json.dumps(state), ex=TTL)

    try:
        await save("running")
        request = QualitySelectionPayload.model_validate(payload.model_dump(exclude={"job_id"}))
        async with AsyncSessionLocal() as db:
            result = await delete_selected_qualities(request, Response(), db, SimpleNamespace(id=owner))
    except HTTPException as exc:
        try:
            await save("failed", error_code=exc.status_code)
        except RedisError:
            log.exception("Could not record quality job failure")
    except Exception:
        log.exception("Quality selection job failed: %s", payload.job_id)
        try:
            await save("failed", error_code=500)
        except RedisError:
            log.exception("Could not record quality job failure")
    else:
        # The operation may already have committed. Never report it as failed
        # merely because recording its result temporarily failed.
        for attempt in range(3):
            try:
                await save("completed", result=result)
                break
            except RedisError:
                if attempt < 2:
                    await asyncio.sleep(1)
                else:
                    log.exception("Could not record completed quality job: %s", payload.job_id)
    finally:
        try:
            await redis.eval("if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end",
                             1, lock_key(owner), str(payload.job_id))
        except RedisError:
            log.exception("Could not release quality job lock")
