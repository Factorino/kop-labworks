from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.channel import ChannelView
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.channel import IChannelReader
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class ListChannelsResponse(DTO):
    channels: tuple[ChannelView, ...]


class ListChannels(Interactor[None, ListChannelsResponse]):
    def __init__(
        self,
        access: AccessService,
        identity_provider: IIdentityProvider,
        channel_reader: IChannelReader,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._channels: IChannelReader = channel_reader

    @override
    async def execute(self, request: None = None) -> ListChannelsResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.VIEW_DRAFTS)
        channels: tuple[ChannelView, ...] = await self._channels.list_all()
        return ListChannelsResponse(channels=channels)
