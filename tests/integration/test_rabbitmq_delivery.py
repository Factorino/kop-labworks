# --- QUEUE: RabbitMQ routing, duplicates, retries and dead lettering --------

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta
import json
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs

import aio_pika
import httpx
import psycopg
from tests.backend import (
    create_channel,
    create_post,
    eventually,
    running_delivery,
    wait_for_delivery,
)

from kop.application.interfaces.messaging.outbox import ClaimedMessage, OutboxMessageId, RoutingKey
from kop.infrastructure.common.id_generator import UUIDv7Generator
from kop.infrastructure.messaging.rabbitmq import (
    TASKS_EXCHANGE,
    RabbitTaskBroker,
    RabbitTaskConsumer,
    dead_queue_name,
    task_queue_name,
)
from kop.main.di.providers.database import database_conninfo


if TYPE_CHECKING:
    from aio_pika.abc import (
        AbstractChannel,
        AbstractExchange,
        AbstractIncomingMessage,
        AbstractQueue,
        AbstractRobustConnection,
    )
    from tests.backend import Platforms

    from kop.application.interfaces.messaging.task_broker import IncomingTask
    from kop.main.config import Config


# QUEUE-04, QUEUE-05
async def test_workers_route_to_distinct_platforms_and_ack_duplicate_without_publishing(
    admin: httpx.AsyncClient,
    broker: Config,
    rabbit_connection: AbstractRobustConnection,
    platforms: Platforms,
) -> None:
    telegram: str = await create_channel(admin, "telegram")
    vk: str = await create_channel(admin, "vk")
    path: str
    post_id: str
    revision: int
    path, post_id, revision = await _publish(admin, [telegram, vk])
    expected: dict[str, str] = {telegram: "synced", vk: "synced"}
    async with running_delivery(broker, "telegram", "vk"):
        targets: dict[str, dict[str, Any]] = await wait_for_delivery(
            admin, post_id, expected, published=True, revision=revision
        )

        assert targets[telegram]["external_url"] == "https://t.me/test-blog/42"
        assert targets[vk]["external_url"] == "https://vk.com/wall-123_7"

        message: dict[str, Any] = json.loads(platforms.calls("sendMessage")[0].content)
        assert "Original" in message["text"]

        vk_message: dict[str, list[str]] = parse_qs(
            platforms.calls("wall.post")[0].content.decode()
        )
        assert "Original" in vk_message["message"][0]

        publisher: RabbitTaskBroker = await RabbitTaskBroker.open(
            rabbit_connection,
            ("telegram", "vk"),
            delivery_limit=broker.rabbitmq.delivery_limit,
        )
        target_id: str = targets[telegram]["target_id"]
        await publisher.publish(
            ClaimedMessage(
                id=UUIDv7Generator[OutboxMessageId]().generate(),
                routing_key=RoutingKey("telegram"),
                payload={"target_id": target_id},
                available_at=datetime.now(UTC),
            )
        )
        # A second post through the same single consumer observes the duplicate
        # ahead of its own task. A clean shutdown later leaves no requeued task.
        later_id: str
        later_revision: int
        _, later_id, later_revision = await _publish(admin, [telegram], title="Later delivery")
        await wait_for_delivery(
            admin,
            later_id,
            {telegram: "synced"},
            published=True,
            revision=later_revision,
        )

    channel: AbstractChannel = await rabbit_connection.channel()
    tasks: AbstractQueue = await channel.get_queue(task_queue_name("telegram"))
    assert await tasks.get(fail=False, timeout=3) is None

    texts: list[str] = [
        json.loads(call.content)["text"] for call in platforms.calls("sendMessage")
    ]
    assert len(texts) == 2
    assert "Blog post" in texts[0]
    assert "Later delivery" in texts[1]
    assert len(platforms.calls("wall.post")) == 1

    row: list[dict[str, Any]] = (
        (await admin.get(f"{path}/delivery")).raise_for_status().json()["deliveries"]
    )
    assert {item["target_id"]: item["published_revision"] for item in row} == {
        target["target_id"]: revision for target in targets.values()
    }


# QUEUE-06
async def test_telegram_rate_limit_delays_edit_while_vk_syncs_independently(
    admin: httpx.AsyncClient,
    broker: Config,
    platforms: Platforms,
) -> None:
    telegram: str = await create_channel(admin, "telegram")
    vk: str = await create_channel(admin, "vk")
    path: str
    post_id: str
    revision: int
    path, post_id, revision = await _publish(admin, [telegram, vk])
    synced: dict[str, str] = {telegram: "synced", vk: "synced"}
    platforms.responses["editMessageText"].append(
        httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 2}})
    )

    async with running_delivery(broker, "telegram", "vk"):
        await wait_for_delivery(admin, post_id, synced, published=True, revision=revision)
        changed: httpx.Response = await admin.patch(
            path, json={"revision": revision, "title": "Changed delivery"}
        )
        new_revision: int = changed.raise_for_status().json()["revision"]
        targets: dict[str, dict[str, Any]] = await wait_for_delivery(
            admin,
            post_id,
            {telegram: "failed", vk: "synced"},
            published=True,
            revision=new_revision,
        )
        current: dict[str, Any] = targets[telegram]

        assert current["attempts"] == 0
        assert current["published_revision"] == revision
        retry_at: datetime = datetime.fromisoformat(current["next_retry_at"])
        assert len(platforms.calls("editMessageText")) == 1

        async with await psycopg.AsyncConnection.connect(database_conninfo(broker.database)) as db:
            rows: psycopg.AsyncCursor[tuple[Any, ...]] = await db.execute(
                "SELECT available_at, dispatched_at FROM outbox "
                "WHERE payload ->> 'target_id' = %s ORDER BY available_at DESC LIMIT 1",
                (current["target_id"],),
            )
            assert await rows.fetchone() == (retry_at, None)
        await wait_for_delivery(admin, post_id, synced, published=True, revision=new_revision)

    assert len(platforms.calls("editMessageText")) == 2
    assert platforms.call_times["editMessageText"][1] >= retry_at
    assert len(platforms.calls("wall.edit")) == 1


# QUEUE-07
async def test_consumer_redelivers_errors_and_dead_letters_malformed_and_poison_messages(
    broker: Config,
    rabbit_connection: AbstractRobustConnection,
) -> None:
    key: RoutingKey = RoutingKey("telegram")
    limit: int = broker.rabbitmq.delivery_limit
    await RabbitTaskBroker.open(rabbit_connection, (key,), delivery_limit=limit)
    channel: AbstractChannel = await rabbit_connection.channel()
    exchange: AbstractExchange = await channel.get_exchange(TASKS_EXCHANGE)
    dead: AbstractQueue = await channel.get_queue(dead_queue_name(key))
    counts: Counter[str] = Counter()
    recovered: asyncio.Event = asyncio.Event()
    consumer: RabbitTaskConsumer = RabbitTaskConsumer(
        rabbit_connection, key, prefetch=1, delivery_limit=limit
    )

    async def handle(task: IncomingTask) -> None:
        assert task.message_id is not None
        counts[task.message_id] += 1
        if task.message_id == "recoverable" and counts["recoverable"] == 2:
            recovered.set()
            return
        raise RuntimeError("handler unavailable")

    for message_id, body in [
        ("recoverable", b"{}"),
        ("malformed", b"invalid JSON"),
        ("poison", b"{}"),
    ]:
        await exchange.publish(aio_pika.Message(body=body, message_id=message_id), routing_key=key)

    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        task: asyncio.Task[None] = group.create_task(consumer.consume(handle))
        try:
            await recovered.wait()
            letters: list[str] = []
            for _ in range(2):

                async def receive() -> str | None:
                    message: AbstractIncomingMessage | None = await dead.get(fail=False, timeout=2)
                    if message is None:
                        return None
                    await message.ack()
                    assert message.message_id is not None
                    return message.message_id

                letters.append(await eventually(receive))
        finally:
            task.cancel()

    assert set(letters) == {"malformed", "poison"}
    assert counts == {"recoverable": 2, "poison": limit + 1}


# QUEUE-09
async def test_relay_reaps_expired_lease_without_automatically_republishing(
    admin: httpx.AsyncClient,
    broker: Config,
    platforms: Platforms,
) -> None:
    telegram: str = await create_channel(admin)
    path: str
    post_id: str
    path, post_id, _revision = await _publish(admin, [telegram])
    target: dict[str, Any] = (
        (await admin.get(f"{path}/delivery")).raise_for_status().json()["deliveries"][0]
    )
    conninfo: str = database_conninfo(broker.database)
    async with await psycopg.AsyncConnection.connect(conninfo) as db:
        await db.execute(
            "UPDATE post_targets SET sync_state = 'in_flight', in_flight_since = %s WHERE id = %s",
            (datetime.now(UTC) - timedelta(hours=1), target["target_id"]),
        )
        await db.execute("UPDATE outbox SET dispatched_at = now()")

    async with running_delivery(broker, "telegram"):
        targets: dict[str, dict[str, Any]] = await wait_for_delivery(
            admin,
            post_id,
            {telegram: "needs_review"},
            published=False,
            revision=None,
        )

    assert targets[telegram]["last_error"]
    assert targets[telegram]["next_retry_at"] is None
    assert not platforms.calls("sendMessage")

    async with await psycopg.AsyncConnection.connect(conninfo) as db:
        rows: psycopg.AsyncCursor[tuple[Any, ...]] = await db.execute(
            "SELECT count(*) FROM outbox"
        )
        assert await rows.fetchone() == (1,)


async def _publish(
    client: httpx.AsyncClient,
    channels: list[str],
    *,
    title: str = "Blog post",
) -> tuple[str, str, int]:
    post_id: str = (await create_post(client, title))["post_id"]
    path: str = f"/admin/posts/{post_id}"
    (await client.put(f"{path}/channels", json={"channel_ids": channels})).raise_for_status()
    response: httpx.Response = await client.post(f"{path}/publish")
    result: dict[str, Any] = response.raise_for_status().json()
    return path, post_id, int(result["revision"])
