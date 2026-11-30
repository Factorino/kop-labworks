from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.domain.value_objects.password import PasswordHash, PlainPassword
from kop.domain.value_objects.username import Username


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class SetPasswordRequest(DTO):
    username: str
    password: str
    unblock: bool = False


class SetPassword(Interactor[SetPasswordRequest, None]):
    def __init__(
        self,
        user_repository: IUserRepository,
        password_hasher: IPasswordHasher,
        session_provider: ISessionProvider,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._user_repo: IUserRepository = user_repository
        self._hasher: IPasswordHasher = password_hasher
        self._sessions: ISessionProvider = session_provider
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: SetPasswordRequest) -> None:
        username = Username(value=request.username)
        user: User | None = await self._user_repo.find_by_username(username, for_update=True)
        if user is None:
            raise UserNotFoundError(field="username", value=str(username))

        password = PlainPassword(value=request.password)
        password_hash: PasswordHash = await self._hasher.hash(password)
        await self._sessions.revoke_all(user.id)
        user.change_password(password_hash)
        if request.unblock and not user.is_active:
            user.unblock()

        await self._user_repo.update(user)
        await self._txm.commit()
