from typing import TYPE_CHECKING, Annotated, override

from pydantic import Field

from kop.application.dto.base import DTO
from kop.application.dto.views.channel import ChannelView
from kop.application.errors.channel import ChannelAlreadyExistsError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.application.interfaces.channels.publisher import (
    ChannelContext,
    ChannelInfo,
    IChannelPublisher,
)
from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.services.access import AccessService
from kop.domain.entities.channel import Channel, ChannelDestination
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import ChannelId
from kop.domain.value_objects.channel_type import ChannelType


if TYPE_CHECKING:
    from datetime import datetime

    from kop.domain.entities.user import User


class CreateChannelRequest(DTO):
    type: str
    destination: Annotated[str, Field(min_length=1, max_length=128)]
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    credentials: dict[str, str]


class CreateChannelResponse(DTO):
    channel: ChannelView


class CreateChannel(Interactor[CreateChannelRequest, CreateChannelResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        channel_repository: IChannelRepository,
        credentials_store: IChannelCredentialsStore,
        registry: IChannelRegistry,
        id_generator: IIdGenerator[ChannelId],
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._channels: IChannelRepository = channel_repository
        self._credentials: IChannelCredentialsStore = credentials_store
        self._registry: IChannelRegistry = registry
        self._id_gen: IIdGenerator[ChannelId] = id_generator
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: CreateChannelRequest) -> CreateChannelResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_CHANNELS)

        channel_type = ChannelType(value=request.type)
        destination: ChannelDestination = ChannelDestination(request.destination.strip())
        publisher: IChannelPublisher = self._registry.publisher(channel_type)
        if await self._channels.exists(channel_type, destination):
            raise ChannelAlreadyExistsError(type=str(channel_type), destination=destination)

        channel_id: ChannelId = self._id_gen.generate()
        context = ChannelContext(
            channel_id=channel_id,
            destination=destination,
            credentials=request.credentials,
        )
        info: ChannelInfo = await publisher.verify(context)

        now: datetime = self._clock.now()
        channel = Channel(
            id=channel_id,
            type=channel_type,
            title=request.title or info.title,
            destination=destination,
            created_at=now,
            updated_at=now,
        )
        async with self._txm.transaction():
            await self._channels.add(channel)
            await self._credentials.save(channel.id, request.credentials)

        channel_view: ChannelView = ChannelView.from_domain(channel)
        return CreateChannelResponse(channel=channel_view)
