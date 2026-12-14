"""V2 health endpoints backed by the production database, Redis, and storage probes."""
from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from app import __version__
from app.v2.application.health import GetReadiness
from app.v2.domain.health import Readiness
from app.v2.infrastructure.health import PlatformReadinessAdapter

router = APIRouter(prefix="/health", tags=["v2-health"])
_readiness = GetReadiness(PlatformReadinessAdapter())


class ReadinessResponse(BaseModel):
    status: str
    ready: bool
    version: str
    components: dict[str, str]


def _response(readiness: Readiness) -> ReadinessResponse:
    return ReadinessResponse(
        status=readiness.status.value,
        ready=readiness.ready,
        version=readiness.version,
        components={name: value.value for name, value in readiness.components.items()},
    )


@router.get("/live", name="v2_live")
async def live() -> dict[str, str | bool]:
    """Process liveness, independent of external services."""
    return {"status": "ok", "alive": True, "version": __version__}


@router.get("/ready", response_model=ReadinessResponse, name="v2_ready")
async def ready(response: Response) -> ReadinessResponse:
    """Readiness from live dependency probes; never reports simulated state."""
    result = await _readiness.execute()
    if not result.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return _response(result)
