from typing import TYPE_CHECKING, override

from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.interactor import Interactor


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class LogoutEverywhere(Interactor[None, None]):
    def __init__(
        self,
        identity_provider: IIdentityProvider,
        session_provider: ISessionProvider,
    ) -> None:
        self._idp: IIdentityProvider = identity_provider
        self._sessions: ISessionProvider = session_provider

    @override
    async def execute(self, request: None = None) -> None:
        user: User = await self._idp.get_current_user()
        await self._sessions.revoke_all(user.id)
