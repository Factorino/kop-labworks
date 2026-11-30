import asyncio
from typing import TYPE_CHECKING, Final

from aio_pika.abc import AbstractRobustConnection
import structlog

from kop.application.interfaces.messaging.outbox import RoutingKey
from kop.infrastructure.common.heartbeat import FileHeartbeat
from kop.infrastructure.messaging.rabbitmq import RabbitTaskConsumer
from kop.main.config.config import Config
from kop.main.worker.container import create_container
from kop.presentation.common.heartbeat import Heartbeat
from kop.presentation.worker.sync_handler import SyncTaskHandler


if TYPE_CHECKING:
    from dishka import AsyncContainer


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)

_HEARTBEAT_SECONDS: Final[int] = 15


async def run_worker(config: Config, routing_key: RoutingKey, stop: asyncio.Event) -> None:
    container: AsyncContainer = create_container(config)
    try:
        connection: AbstractRobustConnection = await container.get(AbstractRobustConnection)
        consumer: RabbitTaskConsumer = RabbitTaskConsumer(
            connection,
            routing_key,
            prefetch=config.rabbitmq.prefetch,
            delivery_limit=config.rabbitmq.delivery_limit,
        )
        heartbeat: FileHeartbeat = FileHeartbeat(
            config.delivery.heartbeat_dir / f"worker-{routing_key}"
        )
        _logger.info("worker.started", channel=routing_key)
        async with asyncio.TaskGroup() as group:
            consuming: asyncio.Task[None] = group.create_task(
                consumer.consume(SyncTaskHandler(container))
            )
            beating: asyncio.Task[None] = group.create_task(_beat(heartbeat))
            stopping: asyncio.Task[bool] = group.create_task(stop.wait())
            await asyncio.wait((consuming, stopping), return_when=asyncio.FIRST_COMPLETED)
            consuming.cancel()
            beating.cancel()
            stopping.cancel()
    finally:
        await container.close()
    _logger.info("worker.stopped", channel=routing_key)


async def _beat(heartbeat: Heartbeat) -> None:
    while True:
        heartbeat.beat()
        await asyncio.sleep(_HEARTBEAT_SECONDS)
