from abc import abstractmethod
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from typing import Protocol

from kop.application.interfaces.notifications.event_notifier import AdminEvent


class IAdminEventStream(Protocol):
    """Expose a live stream of post and delivery notifications."""

    @abstractmethod
    def subscribe(self) -> AbstractAsyncContextManager[AsyncIterator[AdminEvent]]:
        """Close the subscription if the consumer falls behind."""
