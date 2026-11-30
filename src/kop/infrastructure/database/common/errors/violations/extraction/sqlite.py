"""SQLite.

The extended result code is the only thing that tells a primary key clash from
a plain unique one - the messages are identical. sqlcipher3 does not report
extended codes, so the message prefix is kept as a fallback.
"""

from __future__ import annotations

import re
from typing import Any, Final

from kop.infrastructure.database.common.errors.violations import codes
from kop.infrastructure.database.common.errors.violations.extraction.raw import RawError
from kop.infrastructure.database.common.errors.violations.kinds import Kind


_COLUMNS: Final[re.Pattern[str]] = re.compile(
    r"(?:UNIQUE|NOT NULL) constraint failed: (?P<columns>.+)",
)
_CHECK: Final[re.Pattern[str]] = re.compile(r"CHECK constraint failed: (?P<name>.+)")


class SqliteExtractor:
    def extract(self, error: BaseException) -> RawError:
        name: Any = getattr(error, "sqlite_errorname", None)
        code: str | None = name if isinstance(name, str) else None
        message: str = str(error)
        kind: Kind = codes.SQLITE.get(code or "", Kind.UNKNOWN)
        if kind is Kind.UNKNOWN:
            kind = _kind_from_prefix(message)
        table, columns = _columns(message)
        return RawError(
            kind=kind,
            code=code,
            message=message,
            constraint=_check_name(message),
            table=table,
            columns=columns,
            structured=code is not None,
        )


def _kind_from_prefix(message: str) -> Kind:
    for prefix, kind in codes.SQLITE_PREFIXES.items():
        if message.startswith(prefix):
            return kind
    return Kind.UNKNOWN


def _columns(message: str) -> tuple[str | None, tuple[str, ...]]:
    matched: re.Match[str] | None = _COLUMNS.search(message)
    if matched is None:
        return None, ()
    pairs: list[list[str]] = [part.strip().split(".", 1) for part in matched["columns"].split(",")]
    table: str | None = pairs[0][0] if pairs and len(pairs[0]) == 2 else None
    return table, tuple(pair[1] for pair in pairs if len(pair) == 2)


def _check_name(message: str) -> str | None:
    matched: re.Match[str] | None = _CHECK.search(message)
    # SQLite echoes the expression itself when the constraint has no name.
    return matched["name"] if matched else None
