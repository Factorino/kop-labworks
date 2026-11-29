from abc import abstractmethod
from enum import StrEnum
from typing import Protocol

from kop.application.dto.base import DTO
from kop.domain.identifiers import PostId, PostTargetId


class AdminEventType(StrEnum):
    """Kinds of post and delivery changes reported to administrators."""

    POST_CHANGED = "post.changed"
    DELIVERY_CHANGED = "delivery.changed"


class AdminEvent(DTO):
    """Notification identifying the post and optional delivery target that changed."""

    type: AdminEventType
    post_id: PostId
    target_id: PostTargetId | None = None


class IEventNotifier(Protocol):
    """Register notifications for changes made by use cases."""

    @abstractmethod
    async def notify(self, event: AdminEvent) -> None:
        """Deliver the event only if the caller's transaction commits."""
