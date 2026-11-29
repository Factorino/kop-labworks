from typing import TYPE_CHECKING, override

from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class AuthorizeEventStream(Interactor[None, None]):
    def __init__(self, access: AccessService, identity_provider: IIdentityProvider) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider

    @override
    async def execute(self, request: None = None) -> None:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.VIEW_DRAFTS)
