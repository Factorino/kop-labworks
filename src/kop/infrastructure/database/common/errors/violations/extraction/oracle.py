"""Oracle, through cx_Oracle or python-oracledb.

Both wrap an `_Error` object carrying `.code`, `.full_code` and `.message`.
Names come back upper-cased, which the constraint registry normalises.
"""

from __future__ import annotations

import re
from typing import Any, Final

from kop.infrastructure.database.common.errors.violations import codes
from kop.infrastructure.database.common.errors.violations.extraction.raw import RawError
from kop.infrastructure.database.common.errors.violations.kinds import Kind


_CONSTRAINT: Final[re.Pattern[str]] = re.compile(
    r"constraint \((?:[^.()]+\.)?(?P<name>[^)]+)\) violated",
)
# The table and columns clause is an Oracle 23ai addition; older servers omit it.
_TABLE: Final[re.Pattern[str]] = re.compile(
    r"on table (?:\w+\.)?(?P<table>\w+) columns \((?P<columns>[^)]*)\)",
)
_NULL_COLUMN: Final[re.Pattern[str]] = re.compile(
    r'cannot insert NULL into \("[^"]+"\."(?P<table>[^"]+)"\."(?P<column>[^"]+)"\)',
)
_TOO_LARGE: Final[re.Pattern[str]] = re.compile(
    r'value too large for column "[^"]+"\."(?P<table>[^"]+)"\."(?P<column>[^"]+)"',
)


class OracleExtractor:
    def extract(self, error: BaseException) -> RawError:
        args: tuple[Any, ...] = getattr(error, "args", ())
        detail: Any = args[0] if args else None
        code: Any = getattr(detail, "code", None)
        message: str = str(getattr(detail, "message", None) or error)
        table, columns = _location(message)
        return RawError(
            kind=codes.ORACLE.get(code or 0, Kind.UNKNOWN),
            code=_full_code(detail, code),
            message=message,
            constraint=_constraint(message),
            table=table,
            columns=columns,
        )


def _full_code(detail: Any, code: Any) -> str | None:
    full: Any = getattr(detail, "full_code", None)
    if isinstance(full, str):
        return full
    return f"ORA-{code:05d}" if isinstance(code, int) else None


def _constraint(message: str) -> str | None:
    matched: re.Match[str] | None = _CONSTRAINT.search(message)
    return matched["name"] if matched else None


def _location(message: str) -> tuple[str | None, tuple[str, ...]]:
    listed: re.Match[str] | None = _TABLE.search(message)
    if listed is not None:
        columns: tuple[str, ...] = tuple(
            c.strip() for c in listed["columns"].split(",") if c.strip()
        )
        return listed["table"], columns
    single: re.Match[str] | None = _NULL_COLUMN.search(message) or _TOO_LARGE.search(message)
    if single is not None:
        return single["table"], (single["column"],)
    return None, ()
