"""Microsoft SQL Server.

547 is the awkward one: it covers foreign keys in both directions and check
constraints, so the message is the only discriminator. 2627 likewise does not
separate a primary key from a unique constraint by number alone.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Final

from kop.infrastructure.database.common.errors.violations import codes
from kop.infrastructure.database.common.errors.violations.extraction.detail import Detail
from kop.infrastructure.database.common.errors.violations.extraction.raw import RawError
from kop.infrastructure.database.common.errors.violations.kinds import Kind


if TYPE_CHECKING:
    from collections.abc import Mapping


_KEY_CONSTRAINT: Final[re.Pattern[str]] = re.compile(
    r"Violation of (?P<what>UNIQUE KEY|PRIMARY KEY) constraint '(?P<name>[^']+)'",
)
_UNIQUE_INDEX: Final[re.Pattern[str]] = re.compile(r"unique index '(?P<name>[^']+)'")
_OBJECT: Final[re.Pattern[str]] = re.compile(r"in object '(?:[^'.]+\.)?(?P<table>[^']+)'")
_CONFLICT: Final[re.Pattern[str]] = re.compile(
    r'conflicted with the (?P<what>FOREIGN KEY|REFERENCE|CHECK) constraint "(?P<name>[^"]+)"',
)
_CONFLICT_TABLE: Final[re.Pattern[str]] = re.compile(
    r'table "(?:[^".]+\.)?(?:[^".]+)\.(?P<table>[^"]+)"',
)
_NULL_COLUMN: Final[re.Pattern[str]] = re.compile(
    r"Cannot insert the value NULL into column '(?P<column>[^']+)', table '(?P<table>[^']+)'",
)
_DUPLICATE_VALUE: Final[re.Pattern[str]] = re.compile(
    r"duplicate key value is \((?P<values>.*?)\)",
)

_CONFLICT_KINDS: Final[dict[str, Kind]] = {
    "FOREIGN KEY": Kind.FOREIGN_KEY,
    "REFERENCE": Kind.FOREIGN_KEY_CHILD,
    "CHECK": Kind.CHECK,
}


class MsSqlExtractor:
    def extract(self, error: BaseException) -> RawError:
        code: int | None = _code(error)
        message = _message(error)
        kind, detail = self._classify(code, message)
        table: str | None = detail.table or _table(message)
        values: Mapping[str, str] = detail.values or _duplicate_value(message)
        return RawError(
            kind=kind,
            code=str(code) if code is not None else None,
            message=message,
            constraint=detail.constraint,
            table=table,
            columns=detail.columns,
            values=values,
        )

    @staticmethod
    def _classify(code: int | None, message: str) -> tuple[Kind, Detail]:
        if code == codes.MSSQL_AMBIGUOUS:
            matched: re.Match[str] | None = _CONFLICT.search(message)
            if matched is None:
                return Kind.UNKNOWN, Detail()
            table: re.Match[str] | None = _CONFLICT_TABLE.search(message)
            return _CONFLICT_KINDS[matched["what"]], Detail(
                constraint=matched["name"],
                table=table["table"] if table else None,
            )

        kind: Kind = codes.MSSQL.get(code or 0, Kind.UNKNOWN)
        if kind is Kind.UNIQUE:
            return _unique(message)
        if kind is Kind.NOT_NULL:
            null_column: re.Match[str] | None = _NULL_COLUMN.search(message)
            if null_column is not None:
                qualified: str = null_column["table"].rsplit(".", 1)[-1]
                return kind, Detail(table=qualified, columns=(null_column["column"],))
        return kind, Detail()


def _unique(message: str) -> tuple[Kind, Detail]:
    named: re.Match[str] | None = _KEY_CONSTRAINT.search(message)
    if named is not None:
        kind: Kind = Kind.PRIMARY_KEY if named["what"] == "PRIMARY KEY" else Kind.UNIQUE
        return kind, Detail(constraint=named["name"])
    index: re.Match[str] | None = _UNIQUE_INDEX.search(message)
    return Kind.UNIQUE, Detail(constraint=index["name"] if index else None)


def _code(error: BaseException) -> int | None:
    errno: Any = getattr(error, "errno", None)
    if isinstance(errno, int):
        return errno
    args: tuple[Any, ...] = getattr(error, "args", ())
    return args[0] if args and isinstance(args[0], int) else None


def _message(error: BaseException) -> str:
    message: Any = getattr(error, "msg", None)
    if isinstance(message, str):
        return message
    args: tuple[Any, ...] = getattr(error, "args", ())
    raw: object = args[1] if len(args) > 1 else str(error)
    # pymssql hands the message over as bytes.
    if isinstance(raw, bytes | bytearray):
        return raw.decode("utf-8", "replace")
    return str(raw)


def _table(message: str) -> str | None:
    matched: re.Match[str] | None = _OBJECT.search(message) or _CONFLICT_TABLE.search(message)
    return matched["table"] if matched else None


def _duplicate_value(message: str) -> dict[str, str]:
    matched: re.Match[str] | None = _DUPLICATE_VALUE.search(message)
    return {"": matched["values"]} if matched else {}
