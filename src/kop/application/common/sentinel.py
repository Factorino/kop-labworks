from enum import Enum
from typing import Final, Literal, TypeGuard, override


class _NotSet(Enum):
    NOTSET = "NOTSET"

    @override
    def __repr__(self) -> Literal["NOTSET"]:
        return "NOTSET"

    @override
    def __str__(self) -> Literal["NOTSET"]:
        return "NOTSET"

    def __bool__(self) -> Literal[False]:
        return False


NOTSET: Final[Literal[_NotSet.NOTSET]] = _NotSet.NOTSET

type MaybeSet[T] = T | Literal[_NotSet.NOTSET]


def is_set[T](value: MaybeSet[T]) -> TypeGuard[T]:
    return value is not NOTSET
