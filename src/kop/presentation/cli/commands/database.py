from abc import abstractmethod
import asyncio
from dataclasses import dataclass
from typing import Protocol, override

from kop.presentation.cli.commands.base import CliCommand


class IMigrator(Protocol):
    """Manage database revisions from a synchronous adapter."""

    @abstractmethod
    def upgrade(self, revision: str) -> None:
        """Apply migrations up to the target revision."""

    @abstractmethod
    def downgrade(self, revision: str) -> None:
        """Revert migrations down to the target revision."""

    @abstractmethod
    def revision(self, message: str, *, autogenerate: bool) -> None:
        """Create a revision file in the migration source tree."""

    @abstractmethod
    def current(self) -> str | None:
        """Return the applied revision, or None at the base."""


@dataclass(frozen=True, slots=True)
class CreateRevisionRequest:
    message: str
    autogenerate: bool


class UpgradeDatabase(CliCommand[str, None]):
    def __init__(self, migrator: IMigrator) -> None:
        self._migrator: IMigrator = migrator

    @override
    async def execute(self, request: str) -> None:
        await asyncio.to_thread(self._migrator.upgrade, request)


class DowngradeDatabase(CliCommand[str, None]):
    def __init__(self, migrator: IMigrator) -> None:
        self._migrator: IMigrator = migrator

    @override
    async def execute(self, request: str) -> None:
        await asyncio.to_thread(self._migrator.downgrade, request)


class CreateRevision(CliCommand[CreateRevisionRequest, None]):
    def __init__(self, migrator: IMigrator) -> None:
        self._migrator: IMigrator = migrator

    @override
    async def execute(self, request: CreateRevisionRequest) -> None:
        await asyncio.to_thread(
            self._migrator.revision,
            request.message,
            autogenerate=request.autogenerate,
        )


class ShowCurrentRevision(CliCommand[None, str | None]):
    def __init__(self, migrator: IMigrator) -> None:
        self._migrator: IMigrator = migrator

    @override
    async def execute(self, request: None) -> str | None:
        return await asyncio.to_thread(self._migrator.current)
