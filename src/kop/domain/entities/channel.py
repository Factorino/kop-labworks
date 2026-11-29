from datetime import datetime
from typing import NewType

from kop.domain.entities.base import Entity, entity
from kop.domain.identifiers import ChannelId
from kop.domain.value_objects.channel_type import ChannelType


__all__: list[str] = ["Channel", "ChannelDestination", "ChannelId"]

# Where the channel's API delivers posts: a chat id, a group id.
ChannelDestination = NewType("ChannelDestination", str)


@entity
class Channel(Entity[ChannelId]):
    type: ChannelType
    title: str
    destination: ChannelDestination
    is_active: bool = True

    created_at: datetime
    updated_at: datetime

    def rename(self, title: str, now: datetime) -> None:
        self.title = title
        self.updated_at = now

    def activate(self, now: datetime) -> None:
        self.is_active = True
        self.updated_at = now

    def deactivate(self, now: datetime) -> None:
        self.is_active = False
        self.updated_at = now
