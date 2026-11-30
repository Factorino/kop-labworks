from collections.abc import Callable, Sequence
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import ColumnElement, Result, Select, bindparam, func, select, tuple_

from kop.application.dto.query.cursor import CursorPage, CursorPagination, KeysetSort
from kop.application.dto.query.pagination import Page, PageMeta, Pagination
from kop.application.dto.query.sort import SortDirection
from kop.domain.errors.common import ValidationError
from kop.infrastructure.database.models.base import BaseORM
from kop.infrastructure.database.readers.base import SelectExecutor
from kop.infrastructure.database.readers.cursor import decode_cursor, encode_cursor
from kop.infrastructure.database.readers.sorting import order_by
from kop.infrastructure.database.readers.values import QueryColumn, normalize_column_value


if TYPE_CHECKING:
    from sqlalchemy.sql.elements import BindParameter, Tuple


class OffsetPaginator:
    @staticmethod
    async def fetch[RowT, ViewT](
        query: Select[tuple[RowT]],
        pagination: Pagination,
        *,
        execute: SelectExecutor,
        to_view: Callable[[RowT], ViewT],
    ) -> Page[ViewT]:
        count: Select[tuple[int]] = select(func.count()).select_from(
            query.order_by(None).subquery()
        )
        count_result: Result[tuple[int]] = await execute(count)
        total: int = count_result.scalar_one()
        query = query.offset(pagination.offset).limit(pagination.limit)
        result: Result[tuple[RowT]] = await execute(query)
        views: tuple[ViewT, ...] = tuple(to_view(row) for row in result.scalars().unique().all())
        meta: PageMeta = PageMeta(
            page=pagination.page, page_size=pagination.page_size, total=total
        )
        return Page(data=views, meta=meta)


class KeysetPaginator[FieldT: StrEnum]:
    """Page an ordered query using a cursor over non-null, unique row keys."""

    def __init__(self, sort: KeysetSort[FieldT], key: tuple[QueryColumn, ...]) -> None:
        self._sort: KeysetSort[FieldT] = sort
        self._key: tuple[QueryColumn, ...] = key

    async def fetch[RowT: BaseORM, ViewT](
        self,
        query: Select[tuple[RowT]],
        pagination: CursorPagination,
        *,
        execute: SelectExecutor,
        to_view: Callable[[RowT], ViewT],
    ) -> CursorPage[ViewT]:
        if pagination.cursor is not None:
            query = query.where(self._after_cursor(pagination.cursor))

        # The extra row tells us whether a next page exists.
        query = query.order_by(None).order_by(
            *(order_by(column, self._sort.direction) for column in self._key),
        )
        query = query.limit(pagination.limit + 1)
        result: Result[tuple[RowT]] = await execute(query)
        rows: Sequence[RowT] = result.scalars().unique().all()
        page: Sequence[RowT] = rows[: pagination.limit]
        next_cursor: str | None = (
            self._cursor_for(page[-1]) if len(rows) > pagination.limit else None
        )
        return CursorPage(data=tuple(to_view(row) for row in page), next_cursor=next_cursor)

    def _cursor_for(self, row: BaseORM) -> str:
        values: tuple[object, ...] = tuple(getattr(row, column.key) for column in self._key)
        return encode_cursor(self._sort, values)

    def _after_cursor(self, cursor: str) -> ColumnElement[bool]:
        raw: tuple[object, ...] = decode_cursor(cursor, self._sort, size=len(self._key))
        bounds: list[BindParameter[object]] = []
        for column, value in zip(self._key, raw, strict=True):
            if value is None:
                raise ValidationError(subject="cursor", reason="contains a null key")
            bound: object = normalize_column_value(self._sort.field.value, value, column.type)
            bounds.append(bindparam(None, bound, type_=column.type))

        # PostgreSQL can use the composite index for this row-value comparison.
        row_key: Tuple = tuple_(*self._key)
        cursor_key: Tuple = tuple_(*bounds)
        if self._sort.direction is SortDirection.DESC:
            return row_key < cursor_key
        return row_key > cursor_key
