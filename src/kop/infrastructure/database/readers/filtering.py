from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Final, cast

from sqlalchemy import ColumnElement
from sqlalchemy.sql import operators

from kop.application.dto.query.filter import (
    Filter,
    FilterList,
    FilterNull,
    FilterRange,
    OperatorList,
    OperatorNull,
    OperatorRange,
    OperatorScalar,
    OperatorStr,
    ScalarValue,
)
from kop.infrastructure.database.readers.values import QueryColumn, normalize_column_value


type FilterOperator = Callable[[QueryColumn, object], ColumnElement[bool]]


class FilterPredicates[FieldT: StrEnum]:
    def __init__(
        self,
        columns: Mapping[FieldT, QueryColumn],
        *,
        parsers: Mapping[FieldT, Callable[[ScalarValue], object]] | None = None,
    ) -> None:
        self._columns: dict[FieldT, QueryColumn] = dict(columns)
        self._parsers: dict[FieldT, Callable[[ScalarValue], object]] = dict(parsers or {})

    def build(self, filter: Filter[FieldT] | None) -> tuple[ColumnElement[bool], ...]:
        if filter is None:
            return ()

        predicates: list[ColumnElement[bool]] = []
        for param in filter.params:
            column: QueryColumn = self._columns[param.field]
            operator: FilterOperator = _OPERATORS[param.operator]
            value: object
            if isinstance(param, FilterNull):
                value = None
            elif isinstance(param, (FilterList, FilterRange)):
                value = tuple(self._parse_value(param.field, column, item) for item in param.value)
            else:
                value = self._parse_value(param.field, column, param.value)
            predicates.append(operator(column, value))
        return tuple(predicates)

    def _parse_value(self, field: FieldT, column: QueryColumn, value: ScalarValue) -> object:
        parser: Callable[[ScalarValue], object] | None = self._parsers.get(field)
        if parser is not None:
            return parser(value)
        return normalize_column_value(field.value, value, column.type)


def _between(column: QueryColumn, value: object) -> ColumnElement[bool]:
    lower, upper = cast("tuple[object, object]", value)
    return column.between(lower, upper)


def _not_between(column: QueryColumn, value: object) -> ColumnElement[bool]:
    return ~_between(column, value)


_OPERATORS: Final[Mapping[StrEnum, FilterOperator]] = {
    OperatorScalar.EQ: operators.eq,
    OperatorScalar.NE: operators.ne,
    OperatorScalar.GT: operators.gt,
    OperatorScalar.GE: operators.ge,
    OperatorScalar.LT: operators.lt,
    OperatorScalar.LE: operators.le,
    OperatorStr.LIKE: operators.like_op,
    OperatorStr.ILIKE: operators.ilike_op,
    OperatorList.IN: operators.in_op,
    OperatorList.NOT_IN: operators.not_in_op,
    OperatorNull.IS_NULL: operators.is_,
    OperatorNull.IS_NOT_NULL: operators.is_not,
    OperatorRange.BETWEEN: _between,
    OperatorRange.NOT_BETWEEN: _not_between,
}
