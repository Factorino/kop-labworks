from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.session import SessionView
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider, Session
from kop.application.interfaces.common.interactor import Interactor


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class ListOwnSessionsResponse(DTO):
    sessions: tuple[SessionView, ...]


class ListOwnSessions(Interactor[None, ListOwnSessionsResponse]):
    def __init__(
        self,
        identity_provider: IIdentityProvider,
        session_provider: ISessionProvider,
    ) -> None:
        self._idp: IIdentityProvider = identity_provider
        self._sessions: ISessionProvider = session_provider

    @override
    async def execute(self, request: None = None) -> ListOwnSessionsResponse:
        user: User = await self._idp.get_current_user()
        current: Session = await self._idp.get_current_session()
        sessions: list[Session] = await self._sessions.list_active(user.id)
        session_views: tuple[SessionView, ...] = tuple(
            SessionView.from_session(session, current=current.id) for session in sessions
        )
        return ListOwnSessionsResponse(sessions=session_views)
