from abc import abstractmethod
from collections.abc import AsyncIterator
from typing import Protocol

from kop.domain.entities.media_asset import StorageKey


class IMediaStorage(Protocol):
    """Store and stream media bytes under stable keys."""

    @abstractmethod
    async def save(self, key: StorageKey, data: bytes) -> None:
        """Store the full contents of a file under its key."""

    @abstractmethod
    async def open(self, key: StorageKey) -> AsyncIterator[bytes]:
        """Raise `MediaNotFoundError` for a missing file before returning the stream."""

    @abstractmethod
    async def delete(self, key: StorageKey) -> None:
        """Remove the file if it exists."""
