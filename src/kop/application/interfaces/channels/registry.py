from abc import abstractmethod
from typing import Protocol

from kop.application.interfaces.channels.publisher import IChannelPublisher
from kop.domain.value_objects.channel_type import ChannelType


class IChannelRegistry(Protocol):
    """Select the publishing adapter for a channel type."""

    @abstractmethod
    def publisher(self, channel_type: ChannelType) -> IChannelPublisher:
        """Raise `UnsupportedChannelTypeError` if the channel type is unregistered."""

    @abstractmethod
    def types(self) -> frozenset[str]:
        """Return the registered channel type names."""
