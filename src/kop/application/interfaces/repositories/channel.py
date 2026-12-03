from abc import abstractmethod
from collections.abc import Iterable
from typing import Protocol

from kop.domain.entities.channel import Channel, ChannelDestination
from kop.domain.identifiers import ChannelId
from kop.domain.value_objects.channel_type import ChannelType


class IChannelRepository(Protocol):
    """Persist channel configuration apart from its credentials."""

    @abstractmethod
    async def find_by_id(self, channel_id: ChannelId) -> Channel | None:
        """Return the configured channel if it exists."""

    @abstractmethod
    async def find_many(self, channel_ids: Iterable[ChannelId]) -> dict[ChannelId, Channel]:
        """Return existing channels keyed by identifier."""

    @abstractmethod
    async def exists(
        self,
        channel_type: ChannelType,
        destination: ChannelDestination,
    ) -> bool:
        """Check whether the destination is configured for the channel type."""

    @abstractmethod
    async def add(self, channel: Channel) -> None:
        """Stage a new channel in the current transaction."""

    @abstractmethod
    async def update(self, channel: Channel) -> None:
        """Stage changes to an existing channel."""

    @abstractmethod
    async def delete(self, channel: Channel) -> None:
        """Remove a channel and its delivery targets, keeping the associated posts."""
