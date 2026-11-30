import argparse
import asyncio
from contextlib import AsyncExitStack

from dishka import make_async_container

from kop.application.interfaces.messaging.outbox import RoutingKey
from kop.infrastructure.common.heartbeat import FileHeartbeat
from kop.infrastructure.messaging.rabbitmq import RabbitTaskConsumer
from kop.main.channels import CHANNEL_TYPES
from kop.main.config import Config
from kop.main.di.base import AdapterSettings, config_context
from kop.main.di.delivery import DeliveryAdaptersProvider, WorkerProvider, open_broker
from kop.main.di.media import MediaProvider
from kop.main.di.repositories import RepositoriesProvider
from kop.main.di.runtime import RuntimeProvider
from kop.main.di.signals import stop_on_signals
from kop.main.logging import configure_logging
from kop.presentation.common.heartbeat import Heartbeat
from kop.presentation.worker.sync_handler import SyncTaskHandler


def main() -> None:
    """Deliver posts for one supported channel type."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--channel", choices=CHANNEL_TYPES, required=True)
    args = parser.parse_args()
    configure_logging()
    asyncio.run(_run(Config.load(), RoutingKey(args.channel)))


async def run_worker(config: Config, routing_key: RoutingKey, stop: asyncio.Event) -> None:
    """Consume delivery tasks until the caller signals shutdown."""
    async with AsyncExitStack() as cleanup:
        container = make_async_container(
            RuntimeProvider(),
            AdapterSettings(),
            MediaProvider(),
            RepositoriesProvider(),
            DeliveryAdaptersProvider(),
            WorkerProvider(),
            context=config_context(config),
        )
        cleanup.push_async_callback(container.close)
        connection = await open_broker(config.rabbitmq)
        cleanup.push_async_callback(connection.close)
        consumer = RabbitTaskConsumer(
            connection,
            routing_key,
            prefetch=config.rabbitmq.prefetch,
            delivery_limit=config.rabbitmq.delivery_limit,
        )
        heartbeat = FileHeartbeat(config.delivery.heartbeat_dir / f"worker-{routing_key}")
        async with asyncio.TaskGroup() as group:
            consuming = group.create_task(consumer.consume(SyncTaskHandler(container)))
            beating = group.create_task(_beat(heartbeat))
            stopping = group.create_task(stop.wait())
            await asyncio.wait((consuming, stopping), return_when=asyncio.FIRST_COMPLETED)
            consuming.cancel()
            beating.cancel()
            stopping.cancel()


async def _run(config: Config, routing_key: RoutingKey) -> None:
    with stop_on_signals() as stop:
        await run_worker(config, routing_key, stop)


async def _beat(heartbeat: Heartbeat) -> None:
    while True:
        heartbeat.beat()
        await asyncio.sleep(15)
