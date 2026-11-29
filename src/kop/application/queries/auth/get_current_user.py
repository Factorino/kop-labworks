from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.user import CurrentUserView
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.services.access import AccessService


if TYPE_CHECKING:
    from kop.domain.entities.user import User
    from kop.domain.enums.permission import Permission


class GetCurrentUserResponse(DTO):
    user: CurrentUserView


class GetCurrentUser(Interactor[None, GetCurrentUserResponse]):
    def __init__(self, access: AccessService, identity_provider: IIdentityProvider) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider

    @override
    async def execute(self, request: None = None) -> GetCurrentUserResponse:
        user: User = await self._idp.get_current_user()
        permissions: Permission = self._access.permissions_of(user)
        user_view: CurrentUserView = CurrentUserView.from_user(user, permissions)
        return GetCurrentUserResponse(user=user_view)
