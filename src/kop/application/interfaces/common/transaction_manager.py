from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Self


class AbstractTransactionManager(ABC):
    """Manage the persistence transaction shared by a use case."""

    @abstractmethod
    async def commit(self) -> None:
        """Commit the pending changes."""
        raise NotImplementedError

    @abstractmethod
    async def flush(self) -> None:
        """Send pending changes to storage while leaving the transaction open."""
        raise NotImplementedError

    @abstractmethod
    async def rollback(self) -> None:
        """Roll back the pending changes."""
        raise NotImplementedError

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[Self]:
        """Commit on successful exit and roll back on error or cancellation."""
        try:
            yield self
            await self.commit()
        except BaseException as error:
            try:
                await self.rollback()
            except Exception as rollback_error:  # noqa: BLE001
                error.add_note(f"Rollback failed: {rollback_error}")
            raise
