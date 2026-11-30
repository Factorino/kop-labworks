from typing import override

import structlog

from kop.application.errors.auth import (
    AccountDisabledError,
    InvalidSessionError,
    MissingCredentialsError,
)
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import (
    ISessionProvider,
    Session,
    SessionToken,
)
from kop.application.interfaces.repositories.user import IUserRepository
from kop.domain.entities.user import User


class SessionIdentityProvider(IIdentityProvider):
    def __init__(
        self,
        token: str | None,
        session_provider: ISessionProvider,
        user_repository: IUserRepository,
    ) -> None:
        self._token: str | None = token
        self._sessions: ISessionProvider = session_provider
        self._user_repo: IUserRepository = user_repository
        self._resolved: tuple[User, Session] | None = None

    @override
    async def get_current_user(self) -> User:
        user, _ = await self._resolve()
        return user

    @override
    async def get_current_session(self) -> Session:
        _, session = await self._resolve()
        return session

    async def _resolve(self) -> tuple[User, Session]:
        if self._resolved is not None:
            return self._resolved

        if not self._token:
            raise MissingCredentialsError

        session: Session = await self._sessions.resolve(SessionToken(self._token))

        user: User | None = await self._user_repo.find_by_id(session.user_id)
        if user is None:
            await self._sessions.revoke(session.id)
            raise InvalidSessionError

        if not user.is_active:
            await self._sessions.revoke_all(user.id)
            raise AccountDisabledError

        structlog.contextvars.bind_contextvars(user_id=str(user.id))
        self._resolved = (user, session)
        return self._resolved
