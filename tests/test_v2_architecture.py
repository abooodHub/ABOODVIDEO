from app.v2.application.health import GetReadiness
from app.v2.domain.health import HealthStatus, Readiness


class FixedReadinessProvider:
    async def read(self):
        return Readiness(
            status=HealthStatus.DEGRADED,
            version="2.0.0",
            components={"database": HealthStatus.HEALTHY, "redis": HealthStatus.DEGRADED},
        )


def test_readiness_use_case_preserves_real_component_statuses():
    import asyncio

    result = asyncio.run(GetReadiness(FixedReadinessProvider()).execute())

    assert result.ready is True
    assert result.components["database"] is HealthStatus.HEALTHY
    assert result.components["redis"] is HealthStatus.DEGRADED


def test_unhealthy_readiness_is_not_ready():
    result = Readiness(
        status=HealthStatus.UNHEALTHY,
        version="2.0.0",
        components={"database": HealthStatus.UNHEALTHY},
    )

    assert result.ready is False
