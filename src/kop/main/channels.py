from typing import TYPE_CHECKING, Final

import httpx

from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.infrastructure.channels.registry import StaticChannelRegistry
from kop.infrastructure.channels.telegram.publisher import TelegramPublisher
from kop.infrastructure.channels.vk.publisher import VkPublisher
from kop.main.config.channels import ChannelsConfig


if TYPE_CHECKING:
    from kop.application.interfaces.channels.publisher import IChannelPublisher

CHANNEL_TYPES: Final[tuple[str, ...]] = ("telegram", "vk")


# The only place that lists the supported channel types.
def build_channel_registry(
    http: httpx.AsyncClient,
    config: ChannelsConfig,
    media_storage: IMediaStorage,
) -> IChannelRegistry:
    publishers: dict[str, IChannelPublisher] = {
        CHANNEL_TYPES[0]: TelegramPublisher(http, config.telegram.api_base_url, media_storage),
        CHANNEL_TYPES[1]: VkPublisher(
            http,
            media_storage,
            api_base_url=config.vk.api_base_url,
            api_version=config.vk.api_version,
            timeout_seconds=config.vk.timeout_seconds,
            requests_per_second=config.vk.requests_per_second,
        ),
    }
    return StaticChannelRegistry(publishers)
