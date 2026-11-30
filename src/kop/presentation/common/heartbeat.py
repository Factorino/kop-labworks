from abc import abstractmethod
from typing import Protocol


class Heartbeat(Protocol):
    """Record that the service loop is making progress."""

    @abstractmethod
    def beat(self) -> None:
        """Record one heartbeat."""
