from collections.abc import Awaitable
from typing import Any, Protocol

from sqlalchemy import ColumnElement, Result, Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors
from kop.infrastructure.database.models.base import BaseORM


class SelectExecutor(Protocol):
    def __call__[RowT: tuple[Any, ...]](
        self, query: Select[RowT], /
    ) -> Awaitable[Result[RowT]]: ...


class SAReader[ORMT: BaseORM]:
    _model: type[ORMT]

    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    def _select(self) -> Select[tuple[ORMT]]:
        return select(self._model)

    async def _find_row(self, *conditions: ColumnElement[bool]) -> ORMT | None:
        query: Select[tuple[ORMT]] = self._select().where(*conditions)
        result: Result[tuple[ORMT]] = await self._execute(query)
        return result.scalars().first()

    @handle_sqlalchemy_errors
    async def _execute[RowT: tuple[Any, ...]](self, query: Select[RowT]) -> Result[RowT]:
        result: Result[RowT] = await self._session.execute(query)
        return result
