"""Operator-controlled upload drain. Does not deploy or stop containers."""
import argparse
import asyncio
import json
import time
import uuid

from app.ops.deploy_preflight import active_work
from app.services.upload_admission import COUNT, DRAIN, LEASES, RELEASE_DRAIN


async def wait_idle(cache, token, timeout, interval=5):
    deadline = time.monotonic() + timeout
    while True:
        if await cache.get(DRAIN) != token:
            raise RuntimeError("Drain ownership lost")
        initializing = int(await cache.eval(COUNT, 1, LEASES))
        counts = await active_work()
        if await cache.get(DRAIN) != token:
            raise RuntimeError("Drain ownership lost")
        if not initializing and not any(counts.values()):
            return {"state": "drained", "initializing": 0, "counts": counts}
        if time.monotonic() >= deadline:
            return {"state": "busy", "initializing": initializing, "counts": counts}
        await asyncio.sleep(min(interval, max(0, deadline - time.monotonic())))


async def execute(args):
    from app.core.redis import get_cache_client
    cache = get_cache_client()
    if args.action == "begin":
        token = uuid.uuid4().hex
        if not await cache.set(DRAIN, token, nx=True, ex=args.ttl):
            return {"state": "already_draining"}, 3
        return {"state": "draining", "token": token, "ttl_seconds": args.ttl}, 0
    if args.action == "end":
        removed = await cache.eval(RELEASE_DRAIN, 1, DRAIN, args.token)
        return {"state": "resumed" if removed else "ownership_lost"}, 0 if removed else 3
    result = await wait_idle(cache, args.token, args.timeout)
    return result, 0 if result["state"] == "drained" else 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    begin = sub.add_parser("begin")
    begin.add_argument("--ttl", type=int, default=3600, choices=range(60, 86401))
    wait = sub.add_parser("wait")
    wait.add_argument("token")
    wait.add_argument("--timeout", type=int, default=300, choices=range(0, 86401))
    sub.add_parser("end").add_argument("token")
    args = parser.parse_args()
    try:
        result, code = asyncio.run(execute(args))
    except Exception as exc:
        result, code = {"state": "unknown", "error": type(exc).__name__}, 2
    print(json.dumps(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
