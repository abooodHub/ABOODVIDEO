"""Application use case and infrastructure ports for runtime readiness."""
from typing import Protocol
from app.v2.domain.health import Readiness


class ReadinessProvider(Protocol):
    async def read(self) -> Readiness: ...


class GetReadiness:
    def __init__(self, provider: ReadinessProvider):
        self._provider = provider

    async def execute(self) -> Readiness:
        return await self._provider.read()
