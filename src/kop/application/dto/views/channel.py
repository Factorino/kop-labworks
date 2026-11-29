from datetime import datetime
from typing import Self

from kop.application.dto.base import DTO
from kop.domain.entities.channel import Channel
from kop.domain.identifiers import ChannelId


class ChannelView(DTO):
    id: ChannelId
    type: str
    title: str
    destination: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, channel: Channel) -> Self:
        return cls(
            id=channel.id,
            type=str(channel.type),
            title=channel.title,
            destination=channel.destination,
            is_active=channel.is_active,
            created_at=channel.created_at,
            updated_at=channel.updated_at,
        )
