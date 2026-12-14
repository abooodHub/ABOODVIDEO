"""Framework-independent health domain types."""
from dataclasses import dataclass
from enum import StrEnum


class HealthStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass(frozen=True, slots=True)
class Readiness:
    status: HealthStatus
    version: str
    components: dict[str, HealthStatus]

    @property
    def ready(self) -> bool:
        return self.status is not HealthStatus.UNHEALTHY
