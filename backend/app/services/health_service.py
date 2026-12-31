"""Health Check Service orchestrating DB, Redis, and Storage probes."""
import asyncio
from typing import Dict, Any
from app.core.database import check_db_health
from app.core.redis import check_redis_health
from app.utils.disk import probe_storage_health
from app import __version__


class HealthService:
    @staticmethod
    async def get_db_health() -> Dict[str, Any]:
        return await check_db_health()

    @staticmethod
    async def get_redis_health() -> Dict[str, Any]:
        return await check_redis_health()

    @staticmethod
    def get_storage_health() -> Dict[str, Any]:
        try:
            return probe_storage_health()
        except Exception:
            # Never turn an unavailable volume into an unhandled health request
            # or expose local filesystem paths and exception text.
            return {
                "status": "unhealthy",
                "error": "Storage health probe is temporarily unavailable.",
                "code": "STORAGE_UNAVAILABLE",
            }

    @classmethod
    async def get_overall_health(cls, *, include_storage: bool = False) -> Dict[str, Any]:
        # The storage probe performs filesystem I/O, including writes. Keep it
        # off the event loop and run independent service checks concurrently.
        db, redis_res, storage = await asyncio.gather(
            cls.get_db_health(), cls.get_redis_health(),
            asyncio.to_thread(cls.get_storage_health),
        )

        services_status = {
            "database": db.get("status", "unhealthy"),
            "redis": redis_res.get("status", "unhealthy"),
            "storage": storage.get("status", "unhealthy"),
        }

        # Overall calculation
        if any(s == "unhealthy" for s in services_status.values()):
            overall = "unhealthy"
        elif any(s == "degraded" for s in services_status.values()):
            overall = "degraded"
        else:
            overall = "healthy"

        result = {
            "status": overall,
            "version": __version__,
            "services": services_status,
        }
        if include_storage:
            result["storage"] = storage
        return result
