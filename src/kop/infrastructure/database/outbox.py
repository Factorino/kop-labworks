from collections.abc import Callable
from datetime import datetime
from typing import Final, override

from adaptix import P
from adaptix.conversion import from_param, get_converter, impl_converter, link, link_constant
from sqlalchemy import Result, Select, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.messaging.outbox import (
    ClaimedMessage,
    IOutbox,
    IOutboxRelayStore,
    OutboxMessage,
    OutboxMessageId,
)
from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors
from kop.infrastructure.database.models.outbox import OutboxORM


# Wakes the relay immediately; its polling remains the fallback.
OUTBOX_NOTIFY_CHANNEL: Final[str] = "kop_outbox"

_to_claimed: Final[Callable[[OutboxORM], ClaimedMessage]] = get_converter(
    OutboxORM, ClaimedMessage
)


class SAOutbox(IOutbox, IOutboxRelayStore):
    def __init__(
        self,
        session: AsyncSession,
        id_generator: IIdGenerator[OutboxMessageId],
    ) -> None:
        self._session: AsyncSession = session
        self._id_gen: IIdGenerator[OutboxMessageId] = id_generator

    @override
    @handle_sqlalchemy_errors
    async def add(self, message: OutboxMessage) -> None:
        # Trace id of the current request or task, to follow a delivery end to end.
        trace_id: object = structlog.contextvars.get_contextvars().get("trace_id")
        effective_trace: str | None = message.trace_id or (str(trace_id) if trace_id else None)
        row: OutboxORM = _to_orm(message, self._id_gen.generate(), effective_trace)
        self._session.add(row)
        # Transactional: Postgres delivers it on commit, or never.
        await self._session.execute(
            text("SELECT pg_notify(:channel, '')"),
            {"channel": OUTBOX_NOTIFY_CHANNEL},
        )

    @override
    @handle_sqlalchemy_errors
    async def claim(self, limit: int, now: datetime) -> list[ClaimedMessage]:
        query: Select[tuple[OutboxORM]] = (
            select(OutboxORM)
            .where(OutboxORM.dispatched_at.is_(None), OutboxORM.available_at <= now)
            .order_by(OutboxORM.available_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result: Result[tuple[OutboxORM]] = await self._session.execute(query)
        return [_to_claimed(row) for row in result.scalars()]

    @override
    @handle_sqlalchemy_errors
    async def mark_dispatched(
        self,
        message_ids: list[OutboxMessageId],
        now: datetime,
    ) -> None:
        if not message_ids:
            return
        await self._session.execute(
            update(OutboxORM).where(OutboxORM.id.in_(message_ids)).values(dispatched_at=now),
        )


@impl_converter(
    recipe=[
        link(from_param("message_id"), P[OutboxORM].id),
        link(from_param("trace_id"), P[OutboxORM].trace_id),
        link(P[OutboxMessage].available_at, P[OutboxORM].created_at),
        link_constant(P[OutboxORM].dispatched_at, value=None),
    ],
)
def _to_orm(  # type: ignore[empty-body]  # Adaptix generates the implementation.
    message: OutboxMessage, message_id: OutboxMessageId, trace_id: str | None
) -> OutboxORM: ...
