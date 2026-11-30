from collections.abc import Awaitable, Callable, Iterable
from typing import Any, Final, override

import aio_pika
from aio_pika.abc import (
    AbstractChannel,
    AbstractExchange,
    AbstractIncomingMessage,
    AbstractQueue,
    AbstractRobustConnection,
)
import orjson
import structlog

from kop.application.interfaces.messaging.outbox import ClaimedMessage, RoutingKey
from kop.application.interfaces.messaging.task_broker import IncomingTask, ITaskBroker


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)

TASKS_EXCHANGE: Final[str] = "channel.tasks"
DEAD_EXCHANGE: Final[str] = "channel.dead"
TRACE_HEADER: Final[str] = "x-trace-id"


def task_queue_name(routing_key: str) -> str:
    return f"publish.{routing_key}"


def dead_queue_name(routing_key: str) -> str:
    return f"dead.{routing_key}"


async def connect(url: str) -> AbstractRobustConnection:
    return await aio_pika.connect_robust(url, timeout=5)


async def declare_topology(
    channel: AbstractChannel,
    routing_keys: Iterable[str],
    *,
    delivery_limit: int,
) -> AbstractExchange:
    tasks: AbstractExchange = await channel.declare_exchange(
        TASKS_EXCHANGE,
        aio_pika.ExchangeType.DIRECT,
        durable=True,
    )
    dead: AbstractExchange = await channel.declare_exchange(
        DEAD_EXCHANGE,
        aio_pika.ExchangeType.DIRECT,
        durable=True,
    )
    for key in routing_keys:
        await _declare_queues(channel, tasks, dead, key, delivery_limit)
    return tasks


async def _declare_queues(
    channel: AbstractChannel,
    tasks: AbstractExchange,
    dead: AbstractExchange,
    routing_key: str,
    delivery_limit: int,
) -> AbstractQueue:
    dead_queue: AbstractQueue = await channel.declare_queue(
        dead_queue_name(routing_key),
        durable=True,
    )
    await dead_queue.bind(dead, routing_key)

    # Quorum queues count redeliveries, so a poison message is dead-lettered
    # instead of looping.
    queue: AbstractQueue = await channel.declare_queue(
        task_queue_name(routing_key),
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-delivery-limit": delivery_limit,
            "x-dead-letter-exchange": DEAD_EXCHANGE,
            "x-dead-letter-routing-key": routing_key,
        },
    )
    await queue.bind(tasks, routing_key)
    return queue


class RabbitTaskBroker(ITaskBroker):
    def __init__(self, exchange: AbstractExchange) -> None:
        self._exchange: AbstractExchange = exchange

    @classmethod
    async def open(
        cls,
        connection: AbstractRobustConnection,
        routing_keys: Iterable[str],
        *,
        delivery_limit: int,
    ) -> "RabbitTaskBroker":
        channel: AbstractChannel = await connection.channel(
            publisher_confirms=True,
            on_return_raises=True,
        )
        exchange: AbstractExchange = await declare_topology(
            channel,
            routing_keys,
            delivery_limit=delivery_limit,
        )
        return cls(exchange)

    @override
    async def publish(self, message: ClaimedMessage) -> None:
        headers: dict[str, Any] = {}
        if message.trace_id:
            headers[TRACE_HEADER] = message.trace_id
        await self._exchange.publish(
            aio_pika.Message(
                body=orjson.dumps(message.payload),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                # The outbox id, identical when a relay crash republishes the message.
                message_id=str(message.id),
                headers=headers,
            ),
            routing_key=message.routing_key,
            mandatory=True,
            timeout=10,
        )


type TaskHandler = Callable[[IncomingTask], Awaitable[None]]


class RabbitTaskConsumer:
    def __init__(
        self,
        connection: AbstractRobustConnection,
        routing_key: RoutingKey,
        *,
        prefetch: int,
        delivery_limit: int,
    ) -> None:
        self._connection: AbstractRobustConnection = connection
        self._routing_key: RoutingKey = routing_key
        self._prefetch: int = prefetch
        self._delivery_limit: int = delivery_limit

    async def consume(self, handler: TaskHandler) -> None:
        channel: AbstractChannel = await self._connection.channel()
        await channel.set_qos(prefetch_count=self._prefetch)
        tasks: AbstractExchange = await declare_topology(
            channel,
            (),
            delivery_limit=self._delivery_limit,
        )
        dead: AbstractExchange = await channel.get_exchange(DEAD_EXCHANGE)
        queue: AbstractQueue = await _declare_queues(
            channel,
            tasks,
            dead,
            self._routing_key,
            self._delivery_limit,
        )

        async with queue.iterator() as messages:
            async for message in messages:
                await self._handle(message, handler)

    async def _handle(self, message: AbstractIncomingMessage, handler: TaskHandler) -> None:
        payload: dict[str, Any] | None = _parse(message.body)
        if payload is None:
            await _logger.aerror("task.malformed", message_id=message.message_id)
            await message.reject(requeue=False)
            return

        trace_id: object = (message.headers or {}).get(TRACE_HEADER)
        task = IncomingTask(
            message_id=message.message_id,
            routing_key=self._routing_key,
            payload=payload,
            trace_id=str(trace_id) if trace_id else None,
        )
        try:
            await handler(task)
        except Exception:  # noqa: BLE001 — whatever happens must end in a nack, not a lost task.
            # Our own failure (database down, a bug); channel refusals are recorded by the
            # handler. The delivery limit stops a message that always fails.
            await _logger.aexception("task.handler_failed", message_id=message.message_id)
            await message.nack(requeue=True)
            return
        await message.ack()


def _parse(body: bytes) -> dict[str, Any] | None:
    try:
        payload: Any = orjson.loads(body)
    except orjson.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None
