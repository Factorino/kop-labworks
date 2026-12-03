from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import ChannelId


if TYPE_CHECKING:
    from kop.domain.entities.channel import Channel
    from kop.domain.entities.user import User


class DeleteChannelRequest(DTO):
    channel_id: ChannelId


class DeleteChannel(Interactor[DeleteChannelRequest, None]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        channel_repository: IChannelRepository,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._channels: IChannelRepository = channel_repository
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: DeleteChannelRequest) -> None:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_CHANNELS)

        channel: Channel | None = await self._channels.find_by_id(request.channel_id)
        if channel is None:
            return

        await self._channels.delete(channel)
        await self._txm.commit()
