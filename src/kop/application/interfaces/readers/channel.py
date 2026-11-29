from abc import abstractmethod
from typing import Protocol

from kop.application.dto.views.channel import ChannelView
from kop.domain.identifiers import ChannelId


class IChannelReader(Protocol):
    """Load channel views without exposing credentials."""

    @abstractmethod
    async def find_by_id(self, channel_id: ChannelId) -> ChannelView | None:
        """Return the channel view if it exists."""

    @abstractmethod
    async def list_all(self) -> tuple[ChannelView, ...]:
        """Return the views of all configured channels."""
