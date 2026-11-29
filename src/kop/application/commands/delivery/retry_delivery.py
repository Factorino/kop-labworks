from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.errors.channel import ChannelNotFoundError, PostTargetNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.services.access import AccessService
from kop.application.services.delivery import DeliveryScheduler
from kop.domain.enums.delivery import SyncState
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import PostTargetId


if TYPE_CHECKING:
    from datetime import datetime

    from kop.domain.entities.channel import Channel
    from kop.domain.entities.post_target import PostTarget
    from kop.domain.entities.user import User


class RetryDeliveryRequest(DTO):
    target_id: PostTargetId


class RetryDeliveryResponse(DTO):
    target_id: PostTargetId
    sync_state: SyncState


class RetryDelivery(Interactor[RetryDeliveryRequest, RetryDeliveryResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        target_repository: IPostTargetRepository,
        channel_repository: IChannelRepository,
        scheduler: DeliveryScheduler,
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._targets: IPostTargetRepository = target_repository
        self._channels: IChannelRepository = channel_repository
        self._scheduler: DeliveryScheduler = scheduler
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: RetryDeliveryRequest) -> RetryDeliveryResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_POSTS)

        async with self._txm.transaction():
            target: PostTarget | None = await self._targets.find_by_id(
                request.target_id, for_update=True
            )
            if target is None:
                raise PostTargetNotFoundError(value=request.target_id)

            channel: Channel | None = await self._channels.find_by_id(target.channel_id)
            if channel is None:
                raise ChannelNotFoundError(value=target.channel_id)

            now: datetime = self._clock.now()
            target.retry(now)
            await self._targets.update(target)
            await self._scheduler.enqueue(target, channel, at=now)

        return RetryDeliveryResponse(target_id=target.id, sync_state=target.sync_state)
