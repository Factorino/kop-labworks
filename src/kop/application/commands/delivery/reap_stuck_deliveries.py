from datetime import datetime, timedelta
from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.services.delivery import DeliveryScheduler


if TYPE_CHECKING:
    from kop.domain.entities.post_target import PostTarget


class ReapStuckDeliveriesRequest(DTO):
    lease: timedelta
    batch_size: int = 100


class ReapStuckDeliveriesResponse(DTO):
    abandoned: int


_REASON: str = (
    "The worker stopped responding during the call, so it is unknown whether the post "
    "reached the channel. Check the channel, then retry if it did not."
)


class ReapStuckDeliveries(Interactor[ReapStuckDeliveriesRequest, ReapStuckDeliveriesResponse]):
    def __init__(
        self,
        target_repository: IPostTargetRepository,
        scheduler: DeliveryScheduler,
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._targets: IPostTargetRepository = target_repository
        self._scheduler: DeliveryScheduler = scheduler
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: ReapStuckDeliveriesRequest) -> ReapStuckDeliveriesResponse:
        async with self._txm.transaction():
            now: datetime = self._clock.now()
            stuck: list[PostTarget] = await self._targets.find_stuck(
                now - request.lease, request.batch_size
            )
            for target in stuck:
                target.abandon(_REASON, now)
                await self._targets.update(target)
                await self._scheduler.announce(target)
        return ReapStuckDeliveriesResponse(abandoned=len(stuck))
