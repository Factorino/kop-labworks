"""MySQL and MariaDB.

One extractor serves both: the numbers do not collide, and where the servers
differ it is in message wording, which both patterns below cover. SQLSTATE is
useless here - 23000 arrives for unique, primary key, foreign key and not-null
alike - so everything keys off errno.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Final

from kop.infrastructure.database.common.errors.violations import codes
from kop.infrastructure.database.common.errors.violations.extraction.detail import Detail
from kop.infrastructure.database.common.errors.violations.extraction.raw import RawError
from kop.infrastructure.database.common.errors.violations.kinds import Kind


if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


_DUPLICATE: Final[re.Pattern[str]] = re.compile(
    r"Duplicate entry '(?P<value>.*)' for key '(?:(?P<table>[^'.]+)\.)?(?P<key>[^']+)'",
)
_FOREIGN_KEY: Final[re.Pattern[str]] = re.compile(r"CONSTRAINT `(?P<name>[^`]+)` FOREIGN KEY")
_FOREIGN_TABLE: Final[re.Pattern[str]] = re.compile(r"fails \(`[^`]+`\.`(?P<table>[^`]+)`")
_NOT_NULL: Final[re.Pattern[str]] = re.compile(r"Column '(?P<column>[^']+)' cannot be null")
_CHECK_MYSQL: Final[re.Pattern[str]] = re.compile(
    r"Check constraint '(?P<name>[^']+)' is violated",
)
_CHECK_MARIADB: Final[re.Pattern[str]] = re.compile(
    r"CONSTRAINT `(?P<name>[^`]+)` failed for `[^`]+`\.`(?P<table>[^`]+)`",
)
_TOO_LONG: Final[re.Pattern[str]] = re.compile(
    r"Data too long for column '(?P<column>[^']+)'",
)
_BAD_VALUE: Final[re.Pattern[str]] = re.compile(
    r"Incorrect \w+ value: '.*?' for column "
    r"(?:`[^`]+`\.`(?P<table>[^`]+)`\.)?[`'](?P<column>[^`']+)[`']",
)

_PRIMARY: Final[str] = "PRIMARY"


def _duplicate(message: str) -> Detail:
    matched: re.Match[str] | None = _DUPLICATE.search(message)
    if matched is None:
        return Detail()
    # MySQL and MariaDB both discard the pk_* name and report "PRIMARY".
    if matched["key"] == _PRIMARY:
        return Detail(table=matched["table"], primary_key=True)
    return Detail(
        constraint=matched["key"],
        table=matched["table"],
        values={"": matched["value"]},
    )


def _foreign_key(message: str) -> Detail:
    matched: re.Match[str] | None = _FOREIGN_KEY.search(message)
    if matched is None:
        return Detail()
    table: re.Match[str] | None = _FOREIGN_TABLE.search(message)
    return Detail(constraint=matched["name"], table=table["table"] if table else None)


def _not_null(message: str) -> Detail:
    matched: re.Match[str] | None = _NOT_NULL.search(message)
    return Detail(columns=(matched["column"],)) if matched else Detail()


def _check(message: str) -> Detail:
    mysql: re.Match[str] | None = _CHECK_MYSQL.search(message)
    if mysql is not None:
        return Detail(constraint=mysql["name"])
    mariadb: re.Match[str] | None = _CHECK_MARIADB.search(message)
    if mariadb is not None:
        return Detail(constraint=mariadb["name"], table=mariadb["table"])
    return Detail()


def _too_long(message: str) -> Detail:
    matched: re.Match[str] | None = _TOO_LONG.search(message)
    return Detail(columns=(matched["column"],)) if matched else Detail()


def _bad_value(message: str) -> Detail:
    matched: re.Match[str] | None = _BAD_VALUE.search(message)
    if matched is None:
        return Detail()
    return Detail(table=matched["table"], columns=(matched["column"],))


_READERS: Final[Mapping[Kind, Callable[[str], Detail]]] = {
    Kind.UNIQUE: _duplicate,
    Kind.PRIMARY_KEY: _duplicate,
    Kind.FOREIGN_KEY: _foreign_key,
    Kind.FOREIGN_KEY_CHILD: _foreign_key,
    Kind.NOT_NULL: _not_null,
    Kind.CHECK: _check,
    Kind.VALUE_TOO_LONG: _too_long,
    Kind.INVALID_VALUE: _bad_value,
}


class MySqlExtractor:
    def extract(self, error: BaseException) -> RawError:
        errno: int | None = _errno(error)
        message: str = _message(error)
        kind: Kind = codes.MYSQL.get(errno or 0, Kind.UNKNOWN)
        reader: Callable[[str], Detail] | None = _READERS.get(kind)
        detail: Detail = reader(message) if reader is not None else Detail()
        return RawError(
            kind=Kind.PRIMARY_KEY if detail.primary_key else kind,
            code=str(errno) if errno is not None else None,
            message=message,
            constraint=detail.constraint,
            table=detail.table,
            columns=detail.columns,
            values=detail.values,
        )


def _errno(error: BaseException) -> int | None:
    errno: Any = getattr(error, "errno", None)
    if not isinstance(errno, int):
        args: tuple[Any, ...] = getattr(error, "args", ())
        errno = args[0] if args and isinstance(args[0], int) else None
    return errno if isinstance(errno, int) else None


def _message(error: BaseException) -> str:
    # mariadbconnector puts the text in args[0]; everyone else in args[1].
    message: Any = getattr(error, "msg", None)
    if isinstance(message, str):
        return message
    args: tuple[Any, ...] = getattr(error, "args", ())
    if len(args) > 1 and isinstance(args[1], str):
        return args[1]
    return str(error)
