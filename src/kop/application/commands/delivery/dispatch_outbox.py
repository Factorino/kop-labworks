from typing import TYPE_CHECKING, override
from uuid import UUID

from kop.application.dto.base import DTO
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.messaging.outbox import (
    ClaimedMessage,
    IOutboxRelayStore,
    OutboxMessageId,
)
from kop.application.interfaces.messaging.task_broker import ITaskBroker
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.services.delivery import TARGET_ID_KEY
from kop.domain.identifiers import PostTargetId


if TYPE_CHECKING:
    from datetime import datetime


class DispatchOutboxRequest(DTO):
    batch_size: int


class DispatchOutboxResponse(DTO):
    dispatched: int


class DispatchOutbox(Interactor[DispatchOutboxRequest, DispatchOutboxResponse]):
    def __init__(
        self,
        store: IOutboxRelayStore,
        broker: ITaskBroker,
        target_repository: IPostTargetRepository,
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._store: IOutboxRelayStore = store
        self._broker: ITaskBroker = broker
        self._targets: IPostTargetRepository = target_repository
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: DispatchOutboxRequest) -> DispatchOutboxResponse:
        async with self._txm.transaction():
            now: datetime = self._clock.now()
            messages: list[ClaimedMessage] = await self._store.claim(request.batch_size, now)
            if not messages:
                return DispatchOutboxResponse(dispatched=0)

            for message in messages:
                await self._broker.publish(message)

            message_ids: list[OutboxMessageId] = [message.id for message in messages]
            await self._store.mark_dispatched(message_ids, now)

            target_ids: list[PostTargetId] = [
                PostTargetId(UUID(value))
                for message in messages
                if (value := message.payload.get(TARGET_ID_KEY)) is not None
            ]
            await self._targets.mark_queued(target_ids, now)

        return DispatchOutboxResponse(dispatched=len(messages))
