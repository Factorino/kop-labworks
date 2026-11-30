"""Backend code tables.

There is deliberately no shared table across backends: MSSQL 1205 is a deadlock
while MySQL 1205 is a lock wait timeout.
"""

from __future__ import annotations

from typing import Final

from kop.infrastructure.database.common.errors.violations.kinds import Kind


POSTGRES: Final[dict[str, Kind]] = {
    "23505": Kind.UNIQUE,
    "23503": Kind.FOREIGN_KEY,
    "23502": Kind.NOT_NULL,
    "23514": Kind.CHECK,
    "23P01": Kind.EXCLUSION,
    "23001": Kind.FOREIGN_KEY_CHILD,
    "22001": Kind.VALUE_TOO_LONG,
    "22P02": Kind.INVALID_VALUE,
    "22003": Kind.INVALID_VALUE,
    "40P01": Kind.DEADLOCK,
    "40001": Kind.SERIALIZATION,
    "55P03": Kind.LOCK_TIMEOUT,
}

# MySQL and MariaDB share one table: their numbers do not collide, and the
# check-constraint codes differ (3819 against 4025) rather than clash. The
# message formats do differ, which the extractor handles with both patterns.
MYSQL: Final[dict[int, Kind]] = {
    1062: Kind.UNIQUE,
    1586: Kind.UNIQUE,
    1452: Kind.FOREIGN_KEY,
    1451: Kind.FOREIGN_KEY_CHILD,
    1048: Kind.NOT_NULL,
    1364: Kind.NOT_NULL,
    3819: Kind.CHECK,
    4025: Kind.CHECK,
    1406: Kind.VALUE_TOO_LONG,
    1366: Kind.INVALID_VALUE,
    1264: Kind.INVALID_VALUE,
    1213: Kind.DEADLOCK,
    1205: Kind.LOCK_TIMEOUT,
}

SQLITE: Final[dict[str, Kind]] = {
    "SQLITE_CONSTRAINT_UNIQUE": Kind.UNIQUE,
    "SQLITE_CONSTRAINT_PRIMARYKEY": Kind.PRIMARY_KEY,
    "SQLITE_CONSTRAINT_FOREIGNKEY": Kind.FOREIGN_KEY,
    "SQLITE_CONSTRAINT_NOTNULL": Kind.NOT_NULL,
    "SQLITE_CONSTRAINT_CHECK": Kind.CHECK,
    "SQLITE_CONSTRAINT_TRIGGER": Kind.CHECK,
    "SQLITE_BUSY": Kind.LOCK_TIMEOUT,
}

# sqlcipher3 reports the generic SQLITE_CONSTRAINT rather than an extended
# code, leaving the message prefix as the only discriminator.
SQLITE_PREFIXES: Final[dict[str, Kind]] = {
    "UNIQUE constraint failed": Kind.UNIQUE,
    "NOT NULL constraint failed": Kind.NOT_NULL,
    "CHECK constraint failed": Kind.CHECK,
    "FOREIGN KEY constraint failed": Kind.FOREIGN_KEY,
}

# 547 is absent on purpose: it covers foreign keys and check constraints
# alike, so only the message can tell them apart.
MSSQL: Final[dict[int, Kind]] = {
    2627: Kind.UNIQUE,
    2601: Kind.UNIQUE,
    515: Kind.NOT_NULL,
    8152: Kind.VALUE_TOO_LONG,
    2628: Kind.VALUE_TOO_LONG,
    245: Kind.INVALID_VALUE,
    8114: Kind.INVALID_VALUE,
    1205: Kind.DEADLOCK,
}

MSSQL_AMBIGUOUS: Final[int] = 547

ORACLE: Final[dict[int, Kind]] = {
    1: Kind.UNIQUE,
    2291: Kind.FOREIGN_KEY,
    2292: Kind.FOREIGN_KEY_CHILD,
    1400: Kind.NOT_NULL,
    1407: Kind.NOT_NULL,
    2290: Kind.CHECK,
    12899: Kind.VALUE_TOO_LONG,
    1722: Kind.INVALID_VALUE,
    1438: Kind.INVALID_VALUE,
    60: Kind.DEADLOCK,
    8177: Kind.SERIALIZATION,
    54: Kind.LOCK_TIMEOUT,
}
