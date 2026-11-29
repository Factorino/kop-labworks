from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.errors.common import NotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import (
    ISessionProvider,
    Session,
    SessionId,
)
from kop.application.interfaces.common.interactor import Interactor


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class RevokeOwnSessionRequest(DTO):
    session_id: SessionId


class RevokeOwnSession(Interactor[RevokeOwnSessionRequest, None]):
    def __init__(
        self,
        identity_provider: IIdentityProvider,
        session_provider: ISessionProvider,
    ) -> None:
        self._idp: IIdentityProvider = identity_provider
        self._sessions: ISessionProvider = session_provider

    @override
    async def execute(self, request: RevokeOwnSessionRequest) -> None:
        user: User = await self._idp.get_current_user()

        own: list[Session] = await self._sessions.list_active(user.id)
        if all(session.id != request.session_id for session in own):
            raise NotFoundError(entity="Session", value=request.session_id)

        await self._sessions.revoke(request.session_id)
