import asyncio
from collections.abc import Coroutine, Sequence
from typing import Any, override

from kop.application.dto.base import DTO
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.system.dependency_probe import IDependencyProbe


class CheckReadinessResponse(DTO):
    ready: bool
    dependencies: dict[str, bool]


class CheckReadiness(Interactor[None, CheckReadinessResponse]):
    def __init__(self, probes: Sequence[IDependencyProbe]) -> None:
        self._probes: Sequence[IDependencyProbe] = probes

    @override
    async def execute(self, request: None = None) -> CheckReadinessResponse:
        checks: list[Coroutine[Any, Any, bool]] = [probe.is_available() for probe in self._probes]
        results: list[bool] = await asyncio.gather(*checks)
        dependencies: dict[str, bool] = {
            probe.name: result for probe, result in zip(self._probes, results, strict=True)
        }
        return CheckReadinessResponse(ready=all(results), dependencies=dependencies)
