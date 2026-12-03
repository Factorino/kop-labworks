from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.user import CurrentUserView
from kop.application.errors.auth import AccountDisabledError, InvalidCredentialsError
from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import (
    ISessionProvider,
    IssuedSession,
    SessionClient,
)
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.password import PlainPassword
from kop.domain.value_objects.username import Username


if TYPE_CHECKING:
    from kop.domain.enums.permission import Permission


class LoginRequest(DTO):
    username: str
    password: str
    client: SessionClient = SessionClient()


class LoginResponse(DTO):
    user: CurrentUserView
    session: IssuedSession


class Login(Interactor[LoginRequest, LoginResponse]):
    def __init__(
        self,
        access: AccessService,
        user_repository: IUserRepository,
        password_hasher: IPasswordHasher,
        session_provider: ISessionProvider,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._user_repo: IUserRepository = user_repository
        self._hasher: IPasswordHasher = password_hasher
        self._sessions: ISessionProvider = session_provider
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: LoginRequest) -> LoginResponse:
        authenticated: User = await self._authenticate(request)
        async with self._txm.transaction():
            user: User | None = await self._user_repo.find_by_id(authenticated.id, for_update=True)
            if (
                user is None
                or user.username != authenticated.username
                or user.password_hash != authenticated.password_hash
            ):
                raise InvalidCredentialsError

            if not user.is_active:
                raise AccountDisabledError

            session: IssuedSession = await self._sessions.issue(user.id, request.client)

        permissions: Permission = self._access.permissions_of(user)
        user_view: CurrentUserView = CurrentUserView.from_user(user, permissions)
        return LoginResponse(user=user_view, session=session)

    async def _authenticate(self, request: LoginRequest) -> User:
        try:
            username = Username(value=request.username)
            password = PlainPassword(value=request.password)
        except ValidationError:
            await self._hasher.verify_nothing(request.password)
            raise InvalidCredentialsError from None

        user: User | None = await self._user_repo.find_by_username(username)
        if user is None:
            await self._hasher.verify_nothing(request.password)
            raise InvalidCredentialsError

        if not await self._hasher.verify(password, user.password_hash):
            raise InvalidCredentialsError

        return user
