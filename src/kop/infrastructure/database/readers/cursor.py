"""Encode the sort order and last row key as base64url JSON.

The cursor is unsigned because it only positions the query within the
reader's filtered results. The paginator validates keys when binding them.
"""

import base64
import binascii
from enum import StrEnum
from typing import Final

import orjson

from kop.application.dto.query.cursor import KeysetSort
from kop.domain.errors.common import ValidationError


__all__: list[str] = ["decode_cursor", "encode_cursor"]


# Bump when the payload shape changes.
_VERSION: Final[int] = 1
_FIELD_NAME: Final[str] = "cursor"


def encode_cursor[FieldT: StrEnum](sort: KeysetSort[FieldT], values: tuple[object, ...]) -> str:
    payload: dict[str, object] = {
        "v": _VERSION,
        "f": sort.field.value,
        "d": sort.direction.value,
        "k": list(values),
    }
    raw: bytes = orjson.dumps(payload)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode_cursor[FieldT: StrEnum](
    cursor: str, sort: KeysetSort[FieldT], size: int
) -> tuple[object, ...]:
    """Validate the cursor shape and sort order and return untyped JSON keys."""
    payload: object = _load(cursor)

    if not isinstance(payload, dict) or payload.get("v") != _VERSION:
        raise ValidationError(subject=_FIELD_NAME, reason="is malformed or out of date")

    if payload.get("f") != sort.field.value or payload.get("d") != sort.direction.value:
        raise ValidationError(
            subject=_FIELD_NAME,
            reason="was issued for a different sort order",
        )

    key: object = payload.get("k")
    if not isinstance(key, list) or len(key) != size:
        raise ValidationError(subject=_FIELD_NAME, reason="is malformed")

    return tuple(key)


def _load(cursor: str) -> object:
    padded: str = cursor + "=" * (-len(cursor) % 4)
    try:
        return orjson.loads(base64.urlsafe_b64decode(padded.encode()))
    except (binascii.Error, orjson.JSONDecodeError, ValueError) as error:
        raise ValidationError(subject=_FIELD_NAME, reason="is malformed") from error
