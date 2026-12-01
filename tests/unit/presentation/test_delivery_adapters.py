# --- UNIT: Worker and relay adapters ----------------------------------------

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator  # noqa: TC003 — Dishka resolves this at runtime.
from datetime import timedelta
from unittest.mock import AsyncMock, Mock, NonCallableMagicMock, create_autospec
from uuid import UUID

from dishka import AsyncContainer, Provider, Scope, make_async_container, provide

from kop.application.commands.delivery.dispatch_outbox import (
    DispatchOutbox,
    DispatchOutboxRequest,
    DispatchOutboxResponse,
)
from kop.application.commands.delivery.reap_stuck_deliveries import (
    ReapStuckDeliveries,
    ReapStuckDeliveriesRequest,
    ReapStuckDeliveriesResponse,
)
from kop.application.commands.delivery.sync_post_target import (
    SyncPostTarget,
    SyncPostTargetRequest,
)
from kop.application.interfaces.messaging.outbox import RoutingKey
from kop.application.interfaces.messaging.task_broker import IncomingTask
from kop.domain.identifiers import PostTargetId
from kop.presentation.common.heartbeat import Heartbeat
from kop.presentation.relay.loop import OutboxRelay
from kop.presentation.worker.sync_handler import SyncTaskHandler


# UNIT-11
async def test_worker_ignores_bad_ids_and_scopes_valid_tasks() -> None:
    sync: NonCallableMagicMock = create_autospec(SyncPostTarget, instance=True)
    closed: list[None] = []

    class WorkerProvider(Provider):
        @provide(scope=Scope.REQUEST)
        async def interactor(self) -> AsyncIterator[SyncPostTarget]:
            try:
                yield sync
            finally:
                closed.append(None)

    container: AsyncContainer = make_async_container(WorkerProvider())
    try:
        handler: SyncTaskHandler = SyncTaskHandler(container)
        task: IncomingTask = IncomingTask(
            message_id="broken", routing_key=RoutingKey("telegram"), payload={}
        )
        await handler(task)
        sync.execute.assert_not_awaited()
        target_id: PostTargetId = PostTargetId(UUID(int=1))
        valid: IncomingTask = IncomingTask(
            message_id="valid",
            routing_key=RoutingKey("telegram"),
            payload={"target_id": str(target_id)},
            trace_id="trace",
        )
        await handler(valid)
        await handler(valid)
    finally:
        await container.close()

    assert sync.execute.await_count == 2
    sync.execute.assert_awaited_with(SyncPostTargetRequest(target_id=target_id))
    assert len(closed) == 2


# UNIT-11
async def test_relay_keeps_polling_after_transient_failure() -> None:
    stop: asyncio.Event
    wake: asyncio.Event
    stop, wake = asyncio.Event(), asyncio.Event()
    missed: RuntimeError = RuntimeError("database unavailable")

    async def recovered(_request: DispatchOutboxRequest) -> DispatchOutboxResponse:
        if dispatch.execute.await_count == 1:
            raise missed
        stop.set()
        return DispatchOutboxResponse(dispatched=1)

    dispatch: NonCallableMagicMock = create_autospec(DispatchOutbox, instance=True)
    dispatch.execute = AsyncMock(side_effect=recovered)
    reaper: NonCallableMagicMock = create_autospec(ReapStuckDeliveries, instance=True)
    reaper.execute.return_value = ReapStuckDeliveriesResponse(abandoned=1)
    heartbeat: Mock = Mock(spec=Heartbeat)

    class RelayProvider(Provider):
        @provide(scope=Scope.REQUEST)
        def outbox(self) -> DispatchOutbox:
            return dispatch

        @provide(scope=Scope.REQUEST)
        def reap(self) -> ReapStuckDeliveries:
            return reaper

    container: AsyncContainer = make_async_container(RelayProvider())
    lease: timedelta = timedelta(minutes=5)
    try:
        relay: OutboxRelay = OutboxRelay(
            container,
            heartbeat,
            batch_size=5,
            poll_seconds=0.001,
            reaper_interval_seconds=30,
            lease=lease,
        )
        async with asyncio.timeout(1):
            await relay.run(wake, stop)
    finally:
        await container.close()

    assert dispatch.execute.await_count == 2
    reaper.execute.assert_awaited_once_with(ReapStuckDeliveriesRequest(lease=lease))
    assert heartbeat.beat.call_count == 2
