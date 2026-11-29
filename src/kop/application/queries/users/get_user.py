from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.user import UserView
from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.user import IUserReader
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import UserId


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class GetUserRequest(DTO):
    user_id: UserId


class GetUserResponse(DTO):
    user: UserView


class GetUser(Interactor[GetUserRequest, GetUserResponse]):
    def __init__(
        self, access: AccessService, identity_provider: IIdentityProvider, user_reader: IUserReader
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._user_reader: IUserReader = user_reader

    @override
    async def execute(self, request: GetUserRequest) -> GetUserResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_STAFF)

        user: UserView | None = await self._user_reader.find_by_id(request.user_id)
        if user is None:
            raise UserNotFoundError(value=request.user_id)

        return GetUserResponse(user=user)
