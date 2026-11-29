from abc import abstractmethod
from datetime import datetime
from typing import Any, NewType, Protocol
from uuid import UUID

from kop.application.dto.base import DTO


OutboxMessageId = NewType("OutboxMessageId", UUID)
RoutingKey = NewType("RoutingKey", str)


class OutboxMessage(DTO):
    """A message becomes eligible for dispatch at `available_at`."""

    routing_key: RoutingKey
    payload: dict[str, Any]
    available_at: datetime
    trace_id: str | None = None


class ClaimedMessage(OutboxMessage):
    """Message returned by the relay store with its persisted identity."""

    id: OutboxMessageId


class IOutbox(Protocol):
    """Enqueue tasks alongside application writes."""

    @abstractmethod
    async def add(self, message: OutboxMessage) -> None:
        """Write the message in the caller's transaction."""


class IOutboxRelayStore(Protocol):
    """Track messages awaiting publication and their dispatch status."""

    @abstractmethod
    async def claim(self, limit: int, now: datetime) -> list[ClaimedMessage]:
        """Lock due messages until the transaction ends, skipping those already locked."""

    @abstractmethod
    async def mark_dispatched(
        self,
        message_ids: list[OutboxMessageId],
        now: datetime,
    ) -> None:
        """Record broker-confirmed messages as dispatched in the caller's transaction."""
