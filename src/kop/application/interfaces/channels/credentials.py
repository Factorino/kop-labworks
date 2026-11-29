from abc import abstractmethod
from collections.abc import Mapping
from typing import Protocol

from kop.domain.identifiers import ChannelId


class IChannelCredentialsStore(Protocol):
    """Persist encrypted credentials for channel publishers."""

    @abstractmethod
    async def save(self, channel_id: ChannelId, credentials: Mapping[str, str]) -> None:
        """Store the credentials in the same transaction as the channel changes."""

    @abstractmethod
    async def load(self, channel_id: ChannelId) -> Mapping[str, str]:
        """Load the credentials required to call the channel."""
