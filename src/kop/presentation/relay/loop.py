import asyncio
from datetime import timedelta
from time import monotonic

from dishka import AsyncContainer
import structlog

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
from kop.presentation.common.heartbeat import Heartbeat


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)


class OutboxRelay:
    """The relay process's loop: outbox to broker, and the reaper beside it.

    Woken by `wake` — set when Postgres notifies that the outbox grew — or by
    the poll interval, whichever comes first. The poll is what picks up retries
    whose time has come, since nothing notifies about a moment arriving.
    """

    def __init__(
        self,
        container: AsyncContainer,
        heartbeat: Heartbeat,
        *,
        batch_size: int,
        poll_seconds: float,
        reaper_interval_seconds: float,
        lease: timedelta,
    ) -> None:
        self._container: AsyncContainer = container
        self._heartbeat: Heartbeat = heartbeat
        self._batch_size: int = batch_size
        self._poll_seconds: float = poll_seconds
        self._reaper_interval_seconds: float = reaper_interval_seconds
        self._lease: timedelta = lease

    async def run(self, wake: asyncio.Event, stop: asyncio.Event) -> None:
        next_reap: float = 0.0
        while not stop.is_set():
            # Cleared before the batch so a notification during it wakes the next pass.
            wake.clear()
            dispatched: int = await self._dispatch()

            if monotonic() >= next_reap:
                await self._reap()
                next_reap = monotonic() + self._reaper_interval_seconds

            self._heartbeat.beat()
            if dispatched >= self._batch_size:
                continue  # A full batch: more are probably waiting.
            await _wait_for_any(wake, stop, within=self._poll_seconds)

    async def _dispatch(self) -> int:
        try:
            async with self._container() as scope:
                interactor: DispatchOutbox = await scope.get(DispatchOutbox)
                result: DispatchOutboxResponse = await interactor.execute(
                    DispatchOutboxRequest(batch_size=self._batch_size),
                )
        except Exception:
            _logger.exception("relay.dispatch_failed")
            return 0
        if result.dispatched:
            _logger.info("relay.dispatched", count=result.dispatched)
        return result.dispatched

    async def _reap(self) -> None:
        try:
            async with self._container() as scope:
                interactor: ReapStuckDeliveries = await scope.get(ReapStuckDeliveries)
                result: ReapStuckDeliveriesResponse = await interactor.execute(
                    ReapStuckDeliveriesRequest(lease=self._lease),
                )
        except Exception:
            _logger.exception("relay.reap_failed")
            return
        if result.abandoned:
            _logger.warning("relay.deliveries_abandoned", count=result.abandoned)


async def _wait_for_any(*events: asyncio.Event, within: float) -> None:
    waiters: list[asyncio.Task[bool]] = [asyncio.create_task(event.wait()) for event in events]
    try:
        await asyncio.wait(waiters, timeout=within, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for waiter in waiters:
            waiter.cancel()
        await asyncio.gather(*waiters, return_exceptions=True)
