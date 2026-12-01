# --- QUEUE: Transactional outbox, locking, and publisher confirms -----------

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from aio_pika.exceptions import DeliveryError
import psycopg
from psycopg import Notify
import pytest
from sqlalchemy import select
from tests.backend import create_channel, create_post, eventually, running_delivery

from kop.application.commands.delivery.dispatch_outbox import DispatchOutbox, DispatchOutboxRequest
from kop.application.errors.common import ConflictError
from kop.application.interfaces.messaging.outbox import (
    ClaimedMessage,
    OutboxMessage,
    OutboxMessageId,
    RoutingKey,
)
from kop.application.interfaces.notifications.event_notifier import AdminEvent, AdminEventType
from kop.infrastructure.common.clock import SystemClock
from kop.infrastructure.common.id_generator import UUIDv7Generator
from kop.infrastructure.database.models.outbox import OutboxORM
from kop.infrastructure.database.outbox import OUTBOX_NOTIFY_CHANNEL, SAOutbox
from kop.infrastructure.database.repositories.post_target import SAPostTargetRepository
from kop.infrastructure.database.transaction_manager import SATransactionManager
from kop.infrastructure.messaging.rabbitmq import RabbitTaskBroker, task_queue_name
from kop.infrastructure.notifications.pg_notifier import ADMIN_EVENTS_CHANNEL
from kop.main.di.providers.database import database_conninfo


if TYPE_CHECKING:
    from aio_pika.abc import (
        AbstractChannel,
        AbstractIncomingMessage,
        AbstractQueue,
        AbstractRobustConnection,
    )
    import httpx
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
    from tests.backend import Platforms

    from kop.main.config import Config


# QUEUE-01, QUEUE-08
async def test_publishing_commits_post_target_outbox_and_notifications_together(
    admin: httpx.AsyncClient,
    database: Config,
    platforms: Platforms,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel: str = await create_channel(admin)
    post_id: str = (await create_post(admin))["post_id"]
    path: str = f"/admin/posts/{post_id}"
    (await admin.put(f"{path}/channels", json={"channel_ids": [channel]})).raise_for_status()
    conninfo: str = database_conninfo(database.database)
    async with await psycopg.AsyncConnection.connect(conninfo, autocommit=True) as observer:
        await observer.execute(f"LISTEN {OUTBOX_NOTIFY_CHANNEL}")
        await observer.execute(f"LISTEN {ADMIN_EVENTS_CHANNEL}")

        async def rollback(manager: SATransactionManager) -> None:
            await manager.flush()
            # Prove the write reached PostgreSQL before forcing the rollback.
            raise ConflictError(entity="Post", reason="forced rollback")

        with monkeypatch.context() as patch:
            patch.setattr(SATransactionManager, "commit", rollback)
            refused: httpx.Response = await admin.post(f"{path}/publish")
            assert refused.status_code == 409
            assert refused.json()["detail"]["reason"] == "forced rollback"

        # A committed barrier follows any messages the rolled-back transaction
        # could have emitted, so no wall clock delay is needed to check absence.
        async with await psycopg.AsyncConnection.connect(conninfo, autocommit=True) as sender:
            await sender.execute("SELECT pg_notify(%s, 'barrier')", (ADMIN_EVENTS_CHANNEL,))
        before: list[Notify] = [note async for note in observer.notifies(timeout=3, stop_after=1)]

        assert [(note.channel, note.payload) for note in before] == [
            (ADMIN_EVENTS_CHANNEL, "barrier")
        ]
        assert await _post_rows(observer) == [("draft", "absent", "synced", None)]

        (await admin.post(f"{path}/publish")).raise_for_status()
        assert await _post_rows(observer) == [("published", "present", "pending", "telegram")]

        notes: list[Notify] = [note async for note in observer.notifies(timeout=3, stop_after=3)]
        assert [note.channel for note in notes].count(OUTBOX_NOTIFY_CHANNEL) == 1

        events: dict[AdminEventType, AdminEvent] = {
            event.type: event
            for note in notes
            if note.channel == ADMIN_EVENTS_CHANNEL
            for event in [AdminEvent.model_validate_json(note.payload)]
        }
        assert set(events) == {AdminEventType.DELIVERY_CHANGED, AdminEventType.POST_CHANGED}
        delivery: AdminEvent = events[AdminEventType.DELIVERY_CHANGED]
        assert str(delivery.post_id) == post_id

        row: psycopg.AsyncCursor[tuple[Any, ...]] = await observer.execute(
            "SELECT payload ->> 'target_id' FROM outbox"
        )
        assert await row.fetchone() == (str(delivery.target_id),)


# QUEUE-02
async def test_concurrent_claims_skip_locked_rows_and_future_messages(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    now: datetime = datetime.now(UTC)
    async with sessions() as session:
        outbox: SAOutbox = _outbox(session)
        for offset in range(3):
            await outbox.add(
                OutboxMessage(
                    routing_key=RoutingKey("telegram"),
                    payload={"number": offset},
                    available_at=now + timedelta(seconds=offset - 1),
                )
            )
        await session.commit()

    async with asyncio.timeout(4), sessions() as left, sessions() as right:
        first: list[ClaimedMessage] = await _outbox(left).claim(1, now)
        second: list[ClaimedMessage] = await _outbox(right).claim(4, now)

        assert [event.payload for event in first] == [{"number": 0}]
        assert [event.payload for event in second] == [{"number": 1}]

    async with sessions() as session:
        assert [
            event.payload for event in await _outbox(session).claim(4, now + timedelta(seconds=1))
        ] == [{"number": 0}, {"number": 1}, {"number": 2}]


# QUEUE-03
async def test_unroutable_publish_rolls_back_until_relay_can_dispatch(
    sessions: async_sessionmaker[AsyncSession],
    broker: Config,
    rabbit_connection: AbstractRobustConnection,
) -> None:
    now: datetime = datetime.now(UTC)
    payload: dict[str, str] = {"example": "outbox contract"}
    async with sessions() as session:
        await _outbox(session).add(
            OutboxMessage(
                routing_key=RoutingKey("telegram"),
                payload=payload,
                available_at=now,
            )
        )
        await session.commit()

    async with sessions() as session:
        # The exchange exists but has no Telegram binding, so mandatory publish is returned.
        publisher: RabbitTaskBroker = await RabbitTaskBroker.open(
            rabbit_connection,
            (),
            delivery_limit=broker.rabbitmq.delivery_limit,
        )
        relay: DispatchOutbox = DispatchOutbox(
            _outbox(session),
            publisher,
            SAPostTargetRepository(session),
            SystemClock(),
            SATransactionManager(session),
        )
        with pytest.raises(DeliveryError):
            await relay.execute(DispatchOutboxRequest(batch_size=10))

    async with sessions() as session:
        row: OutboxORM = (await session.scalars(select(OutboxORM))).one()
        message_id: OutboxMessageId = row.id
        assert row.dispatched_at is None

    async def dispatched() -> datetime | None:
        async with sessions() as session:
            return await session.scalar(select(OutboxORM.dispatched_at))

    async with running_delivery(broker):
        assert await eventually(dispatched) >= now

    channel: AbstractChannel = await rabbit_connection.channel()
    queue: AbstractQueue = await channel.get_queue(task_queue_name("telegram"))
    message: AbstractIncomingMessage | None = await queue.get(timeout=3)

    assert message is not None
    assert message.message_id == str(message_id)
    assert message.body == b'{"example":"outbox contract"}'

    await message.ack()


def _outbox(session: AsyncSession) -> SAOutbox:
    return SAOutbox(session, UUIDv7Generator[OutboxMessageId]())


async def _post_rows(
    connection: psycopg.AsyncConnection[tuple[object, ...]],
) -> list[tuple[object, ...]]:
    rows: psycopg.AsyncCursor[tuple[object, ...]] = await connection.execute("""
        SELECT p.status, t.desired, t.sync_state, o.routing_key
        FROM posts p JOIN post_targets t ON t.post_id = p.id
        LEFT JOIN outbox o ON o.payload ->> 'target_id' = t.id::text
    """)
    return await rows.fetchall()
