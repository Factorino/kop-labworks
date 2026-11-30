import argparse
import asyncio
from contextlib import suppress

from dishka import make_async_container

from kop.infrastructure.common.heartbeat import FileHeartbeat
from kop.infrastructure.database.outbox import OUTBOX_NOTIFY_CHANNEL
from kop.infrastructure.notifications.pg_listener import listen
from kop.main.config import Config
from kop.main.di.base import AdapterSettings, config_context
from kop.main.di.delivery import DeliveryAdaptersProvider, RelayProvider
from kop.main.di.media import MediaProvider
from kop.main.di.runtime import RuntimeProvider, database_conninfo
from kop.main.di.signals import stop_on_signals
from kop.main.logging import configure_logging
from kop.presentation.relay.loop import OutboxRelay


def main() -> None:
    """Move ready outbox tasks to RabbitMQ and reap expired delivery leases."""
    argparse.ArgumentParser(description=main.__doc__).parse_args()
    configure_logging()
    asyncio.run(_run(Config.load()))


async def run_relay(config: Config, stop: asyncio.Event) -> None:
    """Run the relay and its PostgreSQL listener until asked to stop."""
    wake = asyncio.Event()
    conninfo = database_conninfo(config.database)
    delivery = config.delivery
    heartbeat = FileHeartbeat(delivery.heartbeat_dir / "relay")
    container = make_async_container(
        RuntimeProvider(),
        AdapterSettings(),
        MediaProvider(),
        DeliveryAdaptersProvider(),
        RelayProvider(),
        context=config_context(config),
    )
    listener = asyncio.create_task(
        listen(conninfo, (OUTBOX_NOTIFY_CHANNEL,), lambda _channel, _payload: wake.set())
    )
    try:
        relay = OutboxRelay(
            container,
            heartbeat,
            batch_size=delivery.relay_batch_size,
            poll_seconds=delivery.relay_poll_seconds,
            reaper_interval_seconds=delivery.reaper_interval_seconds,
            lease=delivery.lease,
        )
        await relay.run(wake, stop)
    finally:
        try:
            listener.cancel()
            with suppress(asyncio.CancelledError):
                await listener
        finally:
            await container.close()


async def _run(config: Config) -> None:
    with stop_on_signals() as stop:
        await run_relay(config, stop)
