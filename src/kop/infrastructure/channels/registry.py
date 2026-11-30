from collections.abc import Mapping
from types import MappingProxyType
from typing import override

from kop.application.errors.channel import UnsupportedChannelTypeError
from kop.application.interfaces.channels.publisher import IChannelPublisher
from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.domain.value_objects.channel_type import ChannelType


class StaticChannelRegistry(IChannelRegistry):
    def __init__(self, publishers: Mapping[str, IChannelPublisher]) -> None:
        self._publishers: Mapping[str, IChannelPublisher] = MappingProxyType(dict(publishers))

    @override
    def publisher(self, channel_type: ChannelType) -> IChannelPublisher:
        publisher: IChannelPublisher | None = self._publishers.get(channel_type.value)
        if publisher is None:
            raise UnsupportedChannelTypeError(
                type=channel_type.value,
                known=", ".join(sorted(self._publishers)) or "none",
            )
        return publisher

    @override
    def types(self) -> frozenset[str]:
        return frozenset(self._publishers)
