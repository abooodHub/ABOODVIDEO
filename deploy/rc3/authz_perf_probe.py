"""Isolated playback verifier latency/SQL benchmark for RC3 before/after cache policy."""
import asyncio, json, statistics, sys, time
from pathlib import Path
import redis.asyncio as redis
from sqlalchemy import event
from app.core.config import settings
from app.core.database import AsyncSessionLocal, async_engine
from app.security.playback_session import _authz_snapshot_key, verify_playback_session

async def main():
    state = json.loads(Path(f"/app/storage/temp/rc3-probe-{sys.argv[1]}.json").read_text())
    client = redis.from_url(settings.REDIS_SESSION_URL, decode_responses=True)
    await client.delete(_authz_snapshot_key(state["sid"]))
    statements = 0
    def count_statement(*_args, **_kwargs):
        nonlocal statements
        statements += 1
    event.listen(async_engine.sync_engine, "before_cursor_execute", count_statement)
    async with AsyncSessionLocal() as db:
        ctx, reason = await verify_playback_session(db, client, state["sid"], state["secret"])
        if ctx is None:
            raise RuntimeError(f"warmup denied: {reason}")
        await db.commit()
    statements = 0
    samples = []
    count = 100
    for _ in range(count):
        started = time.perf_counter()
        async with AsyncSessionLocal() as db:
            ctx, reason = await verify_playback_session(db, client, state["sid"], state["secret"])
            if ctx is None:
                raise RuntimeError(f"authorization denied: {reason}")
            await db.commit()
        samples.append((time.perf_counter() - started) * 1000)
    event.remove(async_engine.sync_engine, "before_cursor_execute", count_statement)
    ordered = sorted(samples)
    def pct(p):
        return round(ordered[min(len(ordered)-1, int((len(ordered)-1)*p))], 3)
    print(json.dumps({"requests":count,"db_queries":statements,"db_queries_per_request":round(statements/count,3),
        "latency_ms":{"p50":pct(.50),"p95":pct(.95),"p99":pct(.99)},
        "mean_ms":round(statistics.mean(samples),3)}, sort_keys=True))
    await client.aclose()
asyncio.run(main())
