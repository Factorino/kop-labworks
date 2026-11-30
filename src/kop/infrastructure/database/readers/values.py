from collections.abc import Callable
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Date, DateTime, Uuid
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.types import TypeEngine

from kop.domain.errors.common import ValidationError


type QueryColumn = InstrumentedAttribute[Any]


def normalize_column_value(field: str, value: object, column_type: TypeEngine[Any]) -> object:
    if value is None:
        return None
    if isinstance(column_type, Uuid):
        if isinstance(value, UUID):
            return value
        return _parse(field, value, UUID, "UUID")
    if isinstance(column_type, DateTime):
        moment: datetime = (
            value
            if isinstance(value, datetime)
            else _parse(field, value, datetime.fromisoformat, "datetime")
        )
        if column_type.timezone and moment.utcoffset() is None:
            raise ValidationError(
                subject=field,
                reason="must carry a UTC offset, as the column is timezone-aware",
            )
        return moment
    if isinstance(column_type, Date) and not isinstance(value, date):
        return _parse(field, value, date.fromisoformat, "date")
    return value


def _parse[T](field: str, value: object, parse: Callable[[str], T], expected: str) -> T:
    try:
        if isinstance(value, str):
            return parse(value)
    except ValueError as error:
        raise ValidationError(subject=field, reason=f"is not a valid {expected}") from error
    raise ValidationError(subject=field, reason=f"is not a valid {expected}")
