from abc import abstractmethod
from collections.abc import Hashable
from typing import Protocol


class IIdGenerator[IdT: Hashable](Protocol):
    """Supply identifiers when use cases create entities."""

    @abstractmethod
    def generate(self) -> IdT:
        """Generate a new identifier."""
