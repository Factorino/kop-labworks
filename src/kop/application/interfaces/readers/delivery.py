from abc import abstractmethod
from typing import Protocol

from kop.application.dto.views.delivery import DeliveryView
from kop.domain.identifiers import PostId


class IDeliveryReader(Protocol):
    """Load channel delivery state for account-facing queries."""

    @abstractmethod
    async def list_for_post(self, post_id: PostId) -> tuple[DeliveryView, ...]:
        """Return the delivery views associated with the post."""
