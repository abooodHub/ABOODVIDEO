"""Adapter over the existing platform probes during the V2 transition."""
from app.services.health_service import HealthService
from app.v2.domain.health import HealthStatus, Readiness


class PlatformReadinessAdapter:
    async def read(self) -> Readiness:
        result = await HealthService.get_overall_health()
        components = {
            name: HealthStatus(state)
            for name, state in result["services"].items()
        }
        return Readiness(
            status=HealthStatus(result["status"]),
            version=result["version"],
            components=components,
        )
