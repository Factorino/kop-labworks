from __future__ import annotations

from enum import StrEnum, auto


class Kind(StrEnum):
    UNIQUE = auto()
    PRIMARY_KEY = auto()
    FOREIGN_KEY = auto()
    """A row referenced a parent that does not exist."""
    FOREIGN_KEY_CHILD = auto()
    """A row is still referenced by children and cannot be removed."""
    NOT_NULL = auto()
    CHECK = auto()
    EXCLUSION = auto()
    VALUE_TOO_LONG = auto()
    INVALID_VALUE = auto()
    DEADLOCK = auto()
    SERIALIZATION = auto()
    LOCK_TIMEOUT = auto()
    UNKNOWN = auto()
    """Nothing was recognised. Never mapped unless a rule asks for it by name."""


RETRYABLE: frozenset[Kind] = frozenset({Kind.DEADLOCK, Kind.SERIALIZATION, Kind.LOCK_TIMEOUT})
"""Kinds where the same statement may succeed if simply run again."""
