from collections.abc import Awaitable, Callable
from typing import override

from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.domain.errors.base import AppError
from kop.infrastructure.database.common.errors.handler import (
    handle_sqlalchemy_errors,
    translate_database_errors,
)


class SATransactionManager(AbstractTransactionManager):
    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    async def commit(self) -> None:
        await self._finish(self._session.commit)

    @override
    async def flush(self) -> None:
        await self._finish(self._session.flush)

    @override
    @handle_sqlalchemy_errors
    async def rollback(self) -> None:
        if self._session.in_transaction():
            await self._session.rollback()

    async def _finish(self, operation: Callable[[], Awaitable[None]]) -> None:
        try:
            with translate_database_errors():
                await operation()
        except AppError:
            try:
                await self.rollback()
            except AppError:
                _logger.exception("transaction.rollback_failed")
            raise


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)
