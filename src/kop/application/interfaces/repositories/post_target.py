from abc import abstractmethod
from datetime import datetime
from typing import Protocol

from kop.domain.entities.post_target import PostTarget
from kop.domain.identifiers import PostId, PostTargetId


class IPostTargetRepository(Protocol):
    """Persist the delivery state of posts in their configured channels."""

    @abstractmethod
    async def find_by_id(
        self,
        target_id: PostTargetId,
        *,
        for_update: bool = False,
    ) -> PostTarget | None:
        """Return a target if it exists and lock it through the transaction if requested."""

    @abstractmethod
    async def list_for_post(
        self,
        post_id: PostId,
        *,
        for_update: bool = False,
    ) -> list[PostTarget]:
        """Return all targets for the post and lock them through the transaction if requested."""

    @abstractmethod
    async def find_stuck(self, before: datetime, limit: int) -> list[PostTarget]:
        """Claim in-flight targets whose attempt started before the cutoff.

        Hold locks until the transaction ends and skip targets already locked.
        """

    @abstractmethod
    async def mark_queued(self, target_ids: list[PostTargetId], now: datetime) -> None:
        """Move only pending or failed targets to queued in a single batch."""

    @abstractmethod
    async def add(self, target: PostTarget) -> None:
        """Stage a new delivery target."""

    @abstractmethod
    async def update(self, target: PostTarget) -> None:
        """Stage changes to an existing delivery target."""
