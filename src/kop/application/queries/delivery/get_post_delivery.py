from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.delivery import DeliveryView
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.delivery import IDeliveryReader
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import PostId


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class GetPostDeliveryRequest(DTO):
    post_id: PostId


class GetPostDeliveryResponse(DTO):
    post_id: PostId
    deliveries: tuple[DeliveryView, ...]


class GetPostDelivery(Interactor[GetPostDeliveryRequest, GetPostDeliveryResponse]):
    def __init__(
        self,
        access: AccessService,
        identity_provider: IIdentityProvider,
        delivery_reader: IDeliveryReader,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._deliveries: IDeliveryReader = delivery_reader

    @override
    async def execute(self, request: GetPostDeliveryRequest) -> GetPostDeliveryResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.VIEW_DRAFTS)

        post_id: PostId = request.post_id
        deliveries: tuple[DeliveryView, ...] = await self._deliveries.list_for_post(post_id)
        return GetPostDeliveryResponse(post_id=post_id, deliveries=deliveries)
