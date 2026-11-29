from typing import override

from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider, Session
from kop.application.interfaces.common.interactor import Interactor


class Logout(Interactor[None, None]):
    def __init__(
        self,
        identity_provider: IIdentityProvider,
        session_provider: ISessionProvider,
    ) -> None:
        self._idp: IIdentityProvider = identity_provider
        self._sessions: ISessionProvider = session_provider

    @override
    async def execute(self, request: None = None) -> None:
        session: Session = await self._idp.get_current_session()
        await self._sessions.revoke(session.id)
