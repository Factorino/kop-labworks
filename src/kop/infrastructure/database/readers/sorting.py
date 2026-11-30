from collections.abc import Mapping
from enum import StrEnum
from typing import Any

from sqlalchemy import UnaryExpression

from kop.application.dto.query.sort import Sort, SortDirection
from kop.infrastructure.database.readers.values import QueryColumn


class QuerySort[FieldT: StrEnum]:
    """Convert sort parameters into an ORDER BY with a stable tie-break."""

    def __init__(
        self,
        columns: Mapping[FieldT, QueryColumn],
        *,
        tie_break: tuple[QueryColumn, ...],
    ) -> None:
        self._columns: dict[FieldT, QueryColumn] = dict(columns)
        self._tie_break: tuple[QueryColumn, ...] = tie_break

    def build(self, sort: Sort[FieldT] | None) -> tuple[QueryColumn | UnaryExpression[Any], ...]:
        if sort is None:
            return self._tie_break
        columns: tuple[UnaryExpression[Any], ...] = tuple(
            order_by(self._columns[param.field], param.direction) for param in sort.params
        )
        return (*columns, *self._tie_break)


def order_by(column: QueryColumn, direction: SortDirection) -> UnaryExpression[Any]:
    return column.desc() if direction is SortDirection.DESC else column.asc()
