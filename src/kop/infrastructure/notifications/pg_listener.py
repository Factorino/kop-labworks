import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Final, override

import psycopg
from psycopg import sql
from pydantic import ValidationError
import structlog

from kop.application.interfaces.notifications.event_notifier import AdminEvent
from kop.application.interfaces.notifications.event_stream import IAdminEventStream
from kop.infrastructure.notifications.pg_notifier import ADMIN_EVENTS_CHANNEL


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)

_RECONNECT_DELAY_SECONDS: Final[float] = 2.0


async def listen(
    conninfo: str,
    channels: tuple[str, ...],
    on_notify: Callable[[str, str], None],
) -> None:
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(conninfo, autocommit=True) as conn:
                for channel in channels:
                    await conn.execute(sql.SQL("LISTEN {}").format(sql.Identifier(channel)))
                await _logger.ainfo("notifications.listening", channels=channels)
                async for notification in conn.notifies():
                    on_notify(notification.channel, notification.payload)
        except psycopg.Error:
            await _logger.awarning("notifications.connection_lost")
            await asyncio.sleep(_RECONNECT_DELAY_SECONDS)


class PgAdminEventHub(IAdminEventStream):
    _QUEUE_SIZE: Final[int] = 256

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[AdminEvent | None]] = set()

    def dispatch(self, channel: str, payload: str) -> None:
        if channel != ADMIN_EVENTS_CHANNEL:
            return

        try:
            event: AdminEvent = AdminEvent.model_validate_json(payload)
        except ValidationError:
            _logger.warning("notifications.malformed_event")
            return

        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                # A subscriber that falls behind loses its backlog and its stream ends.
                self._subscribers.discard(queue)
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)

    @override
    @asynccontextmanager
    async def subscribe(self) -> AsyncGenerator[AsyncIterator[AdminEvent]]:
        queue: asyncio.Queue[AdminEvent | None] = asyncio.Queue(maxsize=self._QUEUE_SIZE)
        self._subscribers.add(queue)
        try:
            yield self._drain(queue)
        finally:
            self._subscribers.discard(queue)

    @staticmethod
    async def _drain(queue: asyncio.Queue[AdminEvent | None]) -> AsyncIterator[AdminEvent]:
        while (event := await queue.get()) is not None:
            yield event
