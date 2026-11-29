from abc import abstractmethod
from typing import Any, Protocol

from kop.application.dto.base import DTO
from kop.application.interfaces.messaging.outbox import ClaimedMessage, RoutingKey


class ITaskBroker(Protocol):
    """Publish claimed outbox messages to the task broker."""

    @abstractmethod
    async def publish(self, message: ClaimedMessage) -> None:
        """Return after the broker confirms the publication."""


class IncomingTask(DTO):
    """Task payload and delivery metadata received from the broker."""

    message_id: str | None
    routing_key: RoutingKey
    payload: dict[str, Any]
    trace_id: str | None = None
