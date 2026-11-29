from abc import abstractmethod
from typing import ClassVar, Protocol


class IDependencyProbe(Protocol):
    """Report readiness for one named external dependency."""

    name: ClassVar[str]

    @abstractmethod
    async def is_available(self) -> bool:
        """Return whether the dependency is ready to serve requests."""
