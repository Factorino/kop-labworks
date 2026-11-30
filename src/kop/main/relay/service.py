import asyncio
from contextlib import suppress
from typing import TYPE_CHECKING

import structlog

from kop.infrastructure.common.heartbeat import FileHeartbeat
from kop.infrastructure.database.outbox import OUTBOX_NOTIFY_CHANNEL
from kop.infrastructure.notifications.pg_listener import listen
from kop.main.config.config import Config
from kop.main.di.providers.database import database_conninfo
from kop.main.relay.container import create_container
from kop.presentation.relay.loop import OutboxRelay


if TYPE_CHECKING:
    from dishka import AsyncContainer

    from kop.main.config.delivery import DeliveryConfig


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)


async def run_relay(config: Config, stop: asyncio.Event) -> None:
    wake: asyncio.Event = asyncio.Event()
    conninfo: str = database_conninfo(config.database)
    delivery: DeliveryConfig = config.delivery
    heartbeat: FileHeartbeat = FileHeartbeat(delivery.heartbeat_dir / "relay")
    container: AsyncContainer = create_container(config)
    try:
        listener: asyncio.Task[None] = asyncio.create_task(
            listen(conninfo, (OUTBOX_NOTIFY_CHANNEL,), lambda _channel, _payload: wake.set())
        )
        try:
            relay: OutboxRelay = OutboxRelay(
                container,
                heartbeat,
                batch_size=delivery.relay_batch_size,
                poll_seconds=delivery.relay_poll_seconds,
                reaper_interval_seconds=delivery.reaper_interval_seconds,
                lease=delivery.lease,
            )
            _logger.info("relay.started")
            await relay.run(wake, stop)
        finally:
            listener.cancel()
            with suppress(asyncio.CancelledError):
                await listener
    finally:
        await container.close()
    _logger.info("relay.stopped")
