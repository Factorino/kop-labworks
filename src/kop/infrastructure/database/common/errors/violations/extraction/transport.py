from __future__ import annotations

import re
from typing import Any, Final, override


class DirectTransport:
    def unwrap(self, error: BaseException) -> BaseException:
        return error


# ODBC messages arrive as a bracketed SQLSTATE, then bracketed vendor, driver
# and server names, then the server's own text, and finally the native code in
# parentheses followed by the ODBC function that failed.
_ODBC_MESSAGE: Final[re.Pattern[str]] = re.compile(
    r"^(?:\[[^\]]*\]\s*)*(?P<message>.*?)\s*\((?P<code>\d+)\)(?:\s*\(SQL\w+\))?\s*$",
    re.DOTALL,
)


class OdbcError(Exception):
    """An ODBC error restated in the (code, message) shape backends expect.

    ODBC is a transport rather than a backend: it wraps the server's own
    message and puts SQLSTATE where drivers usually keep the native code. Once
    unwrapped, the ordinary backend extractor applies unchanged.
    """

    def __init__(self, code: int | None, message: str, sqlstate: str | None) -> None:
        super().__init__(code, message)
        self.errno = code
        self.msg = message
        self.sqlstate = sqlstate

    @override
    def __str__(self) -> str:
        return self.msg


class OdbcTransport:
    def unwrap(self, error: BaseException) -> BaseException:
        args: tuple[Any, ...] = getattr(error, "args", ())
        if len(args) < 2 or not isinstance(args[1], str):
            return error
        sqlstate: str | None = args[0] if isinstance(args[0], str) else None
        matched: re.Match[str] | None = _ODBC_MESSAGE.match(args[1])
        if matched is None:
            return OdbcError(None, args[1], sqlstate)
        return OdbcError(int(matched["code"]), matched["message"], sqlstate)


ODBC_DRIVERS: Final[frozenset[str]] = frozenset({"pyodbc", "aioodbc"})

_DIRECT: Final[DirectTransport] = DirectTransport()
_ODBC: Final[OdbcTransport] = OdbcTransport()


def transport_for(driver: str | None) -> DirectTransport | OdbcTransport:
    return _ODBC if driver in ODBC_DRIVERS else _DIRECT
