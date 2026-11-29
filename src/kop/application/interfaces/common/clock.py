from abc import abstractmethod
from datetime import datetime
from typing import Protocol


class IClock(Protocol):
    """Supply the current time to use cases."""

    @abstractmethod
    def now(self) -> datetime:
        """Return the current timestamp."""
