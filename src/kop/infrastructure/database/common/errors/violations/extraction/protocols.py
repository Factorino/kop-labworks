from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable


if TYPE_CHECKING:
    from kop.infrastructure.database.common.errors.violations.extraction.raw import RawError


@runtime_checkable
class Transport(Protocol):
    def unwrap(self, error: BaseException) -> BaseException: ...


@runtime_checkable
class ErrorExtractor(Protocol):
    def extract(self, error: BaseException) -> RawError: ...
