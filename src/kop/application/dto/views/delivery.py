from datetime import datetime

from kop.application.dto.base import DTO
from kop.domain.enums.delivery import DesiredPresence, SyncState
from kop.domain.identifiers import ChannelId, PostTargetId


class DeliveryChannelView(DTO):
    id: ChannelId
    type: str
    title: str
    is_active: bool


class DeliveryView(DTO):
    target_id: PostTargetId
    channel: DeliveryChannelView
    selected: bool
    desired: DesiredPresence
    desired_revision: int
    sync_state: SyncState
    is_published: bool
    external_url: str | None
    published_revision: int | None
    published_at: datetime | None
    attempts: int
    next_retry_at: datetime | None
    last_error: str | None
    updated_at: datetime
