from __future__ import annotations

from typing import TYPE_CHECKING

from kop.infrastructure.database.common.errors.violations.extraction.mssql import (
    MsSqlExtractor,
)
from kop.infrastructure.database.common.errors.violations.extraction.mysql import (
    MySqlExtractor,
)
from kop.infrastructure.database.common.errors.violations.extraction.oracle import (
    OracleExtractor,
)
from kop.infrastructure.database.common.errors.violations.extraction.postgresql import (
    PostgresExtractor,
)
from kop.infrastructure.database.common.errors.violations.extraction.sqlite import (
    SqliteExtractor,
)


if TYPE_CHECKING:
    from collections.abc import Mapping

    from kop.infrastructure.database.common.errors.violations.extraction.protocols import (
        ErrorExtractor,
    )


class ExtractorRegistry:
    def __init__(self, extractors: Mapping[str, ErrorExtractor] | None = None) -> None:
        self._extractors: dict[str, ErrorExtractor] = dict(extractors or {})

    def register(self, backend: str, extractor: ErrorExtractor) -> None:
        self._extractors[backend] = extractor

    def get(self, backend: str) -> ErrorExtractor | None:
        return self._extractors.get(backend)

    @property
    def backends(self) -> frozenset[str]:
        return frozenset(self._extractors)


def default_extractors() -> ExtractorRegistry:
    mysql: MySqlExtractor = MySqlExtractor()
    return ExtractorRegistry(
        {
            "postgresql": PostgresExtractor(),
            "mysql": mysql,
            "mariadb": mysql,
            "sqlite": SqliteExtractor(),
            "mssql": MsSqlExtractor(),
            "oracle": OracleExtractor(),
        },
    )
