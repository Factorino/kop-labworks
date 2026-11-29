from typing import TYPE_CHECKING, override

from kop.application.common.sentinel import NOTSET, MaybeSet, is_set
from kop.application.dto.base import DTO
from kop.application.dto.views.channel import ChannelView
from kop.application.errors.channel import ChannelNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.application.interfaces.channels.publisher import ChannelContext
from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import ChannelId


if TYPE_CHECKING:
    from datetime import datetime

    from kop.application.interfaces.channels.publisher import IChannelPublisher
    from kop.domain.entities.channel import Channel
    from kop.domain.entities.user import User


class UpdateChannelBody(DTO):
    title: MaybeSet[str] = NOTSET
    is_active: MaybeSet[bool] = NOTSET
    credentials: MaybeSet[dict[str, str]] = NOTSET


class UpdateChannelRequest(UpdateChannelBody):
    channel_id: ChannelId


class UpdateChannelResponse(DTO):
    channel: ChannelView


class UpdateChannel(Interactor[UpdateChannelRequest, UpdateChannelResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        channel_repository: IChannelRepository,
        credentials_store: IChannelCredentialsStore,
        registry: IChannelRegistry,
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._channels: IChannelRepository = channel_repository
        self._credentials: IChannelCredentialsStore = credentials_store
        self._registry: IChannelRegistry = registry
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: UpdateChannelRequest) -> UpdateChannelResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_CHANNELS)

        channel: Channel | None = await self._channels.find_by_id(request.channel_id)
        if channel is None:
            raise ChannelNotFoundError(value=request.channel_id)

        if is_set(request.credentials):
            publisher: IChannelPublisher = self._registry.publisher(channel.type)
            context = ChannelContext(
                channel_id=channel.id,
                destination=channel.destination,
                credentials=request.credentials,
            )
            await publisher.verify(context)

        now: datetime = self._clock.now()
        if is_set(request.title):
            channel.rename(request.title, now)
        if is_set(request.is_active):
            if request.is_active:
                channel.activate(now)
            else:
                channel.deactivate(now)

        async with self._txm.transaction():
            await self._channels.update(channel)
            if is_set(request.credentials):
                await self._credentials.save(channel.id, request.credentials)

        channel_view: ChannelView = ChannelView.from_domain(channel)
        return UpdateChannelResponse(channel=channel_view)
